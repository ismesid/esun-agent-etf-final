"""
程式驗證 Claude 的事件建議 (模型自報的信心不採用)。全部規則在此, 上限來自 configs/event_overlay.json。
本模組只判斷「證據與權限」; 股數一律由 restrict.plan_day 依規則計算 (驗證器的輸出不含任何數量)。
卡片 (論點卡) 檢查:
  引用: source_id 必須屬於該公司在 EvidencePack 的文件 (否則 = 錯公司/偽引用); quote 必須逐字出現在該文件摘錄 (NFKC、去空白後比對), 10–200 字
  時點: 文件 first_seen_at 與 published_at ≤ cutoff; 行動卡至少一份 in_window 文件 (舊聞重刊不算新事件)
  內容: 判決/定罪類主張須有判決/處分類一手引文; 「超預期/共識」須有引文支持; 不得以 K 線/技術面為理由
  格式錯誤 (欄位缺漏、型別不符) → 卡片不通過, 不丟例外
LIFT (解除持久限制): 只限生效中的限制; 需窗口內、時間已知的一手文件
第二層 B: 只限現有持股; REDUCE/EXIT_REVIEW 需一手文件且時間已知; 已有生效限制者不得再提 (例外: CAP 升級為 EXIT 且為不同事件);
          REDUCE 不足一張 → 拒絕; 新限制超過同時生效上限 → 拒絕 (未解風險)
第一層 A: 只限 F4 待買/加碼或候選前 K 名; 證據強度 ≥ moderate; 每交易日不同股票累計 ≤ 上限 (跨重跑); 已有生效限制者不再提;
          超過同時生效上限 → 只當天有效 (persist=False)
第三層 C (換股) 已關閉: 提案中的 layer_C 一律忽略
"""
from __future__ import annotations
import math, re, unicodedata
import pandas as pd
from . import store as ST

LOT = 1000
VERDICT_CLAIM = re.compile(r"敗訴|判決確定|定讞|定罪|有罪|裁罰確定|已遭判|被判")
VERDICT_EVID = re.compile(r"判決|定讞|裁定|罰鍰|處分|有罪|敗訴|裁罰")
EXPECT_CLAIM = re.compile(r"超預期|優於預期|低於預期|不如預期|市場共識|共識預期")
EXPECT_EVID = re.compile(r"預期|共識|財測|預估|展望|guidance", re.I)
TECH = re.compile(r"K線|Ｋ線|均線|技術面|型態|突破|支撐|壓力|黃金交叉|死亡交叉|RSI|MACD|KD值", re.I)
STRENGTH = {"weak": 0, "moderate": 1, "strong": 2}


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s if isinstance(s, str) else ""))


def _items(p, key):
    x = p.get(key) if isinstance(p, dict) else None
    return [i for i in x if isinstance(i, dict)] if isinstance(x, list) else []


def check_card(card, pack, cutoff):
    """回傳 (ok, problems, info)。info: in_window, primary, primary_known_time, docs(source_ids), evidence_hashes, event_id"""
    try:
        return _check_card(card, pack, cutoff)
    except (TypeError, AttributeError, KeyError, ValueError) as e:
        return False, [f"卡片格式錯誤: {type(e).__name__}"], {}


def _check_card(card, pack, cutoff):
    comp = {x["code"]: x for x in pack["companies"]}
    probs = []; t = card.get("ticker")
    if t not in comp: return False, [f"ticker {t} 不在深度研究集合"], {}
    docs = {d["source_id"]: d for d in comp[t]["documents"]}
    keys = [t] + [n for n in [re.sub(r"[\s\*]|-KY$|KY$", "", str(comp[t].get("name", "")))] if len(n) >= 2]
    allx = {}                                          # 同一文件在各公司下的摘錄 (模型看到的全部內容)
    for x in pack["companies"]:
        for d in x["documents"]: allx.setdefault(d["source_id"], []).append(d)
    for sid, ds in allx.items():                       # 文件因每家數量上限被列在他公司名下: 內文確實提到本公司才可引用
        if any(any(k in d["excerpt"] or k in d.get("title", "") for k in keys) for d in ds):
            docs[sid] = dict(ds[0], excerpt=" … ".join(d["excerpt"] for d in ds))
    cutoff = pd.Timestamp(cutoff)
    facts = [f for f in card.get("facts", []) if isinstance(f, dict)] if isinstance(card.get("facts"), list) else []
    if not facts: probs.append("沒有事實引用")
    used = []
    for f in facts:
        sid = f.get("source_id"); q = norm(f.get("quote"))
        if sid not in docs:
            other = [x["code"] for x in pack["companies"] if any(d["source_id"] == sid for d in x["documents"])]
            probs.append(f"{sid}: 不是 {t} 的文件" + (f" (屬於 {other})" if other else " (不存在, 偽引用)")); continue
        d = docs[sid]
        if not (10 <= len(q) <= 200): probs.append(f"{sid}: 引文長度 {len(q)} 不在 10–200")
        elif q not in norm(d["excerpt"]): probs.append(f"{sid}: 引文未逐字出現在文件中")
        if pd.Timestamp(d["first_seen_at"]) > cutoff: probs.append(f"{sid}: 取得時間晚於 cutoff")
        if d.get("published_at") and pd.Timestamp(d["published_at"]) > cutoff: probs.append(f"{sid}: 發布時間晚於 cutoff (未來資訊)")
        used.append(d)
    txt = " ".join(str(card.get(k, "")) for k in ("interpretation", "novelty", "rationale_vs_f4", "expectation_comparison")) + " " + " ".join(str(f.get("claim", "")) for f in facts)
    quotes = " ".join(str(f.get("quote", "")) for f in facts)
    prim_quotes = " ".join(str(f.get("quote", "")) for f in facts if docs.get(f.get("source_id"), {}).get("source_type") == "primary_official")
    if VERDICT_CLAIM.search(txt) and not VERDICT_EVID.search(prim_quotes): probs.append("主張已判決/定罪, 但一手引文只支持程序階段 (主張強於證據)")
    if EXPECT_CLAIM.search(txt) and not EXPECT_EVID.search(quotes): probs.append("「超預期/共識」沒有引文支持")
    if TECH.search(txt): probs.append("以 K 線/技術面為理由")
    act = card.get("proposed_action")
    in_win = any(d["in_window"] for d in used)
    if act not in ("NO_CHANGE", "HOLD") and not in_win: probs.append("沒有窗口內的新文件 (舊聞不構成新催化因素)")
    prim_known = any(d["source_type"] == "primary_official" and d["in_window"] and d.get("time_precision") in ("second", "date") for d in used)
    info = dict(in_window=in_win, primary_known_time=prim_known, primary=any(d["source_type"] == "primary_official" for d in used),
                docs=[d["source_id"] for d in used], evidence_hashes=sorted({pack["doc_index"].get(d["source_id"], {}).get("content_hash", d["source_id"]) for d in used}),
                event_id=ST.event_id(t, [dict(source_id=d["source_id"], source_type=d["source_type"], published_at=d.get("published_at")) for d in used]))
    return not probs, probs, info


def validate(proposal, pack, ctx, *, cfg, quota, active, trade_date, cutoff):
    """ctx: candidates [{code, cand_rank, legal}], held {code: shares}, pending_buys [...]; active: 生效中限制 (restrict.fold)
    回傳 dict(accepted=dict(A=[{ticker, card_id, event_id, persist}], B=[{ticker, action, card_id, event_id, replaces}], LIFT=[{ticker, card_id, event_id}]),
              rejected=[...], cards={...}, quota_after)"""
    K = cfg["candidate_top_k"]; R = cfg["restrictions"]
    cands = {x["code"] for x in ctx["candidates"][:K]}
    held = {c: int(q) for c, q in ctx["held"].items() if q > 0}
    cards, rej = {}, []
    for cd in _items(proposal, "cards"):
        ok, pr, info = check_card(cd, pack, cutoff)
        cards[cd.get("card_id")] = dict(card=cd, ok=ok, problems=pr, info=info)
    q = dict(quota, A_codes=list(quota.get("A_codes", [])))
    acc = dict(A=[], B=[], LIFT=[])
    remaining = {r["ticker"]: r for r in active}

    def card_for(item, ticker, action):
        c = cards.get(item.get("card_id"))
        if c is None: return None, "引用的論點卡不存在"
        if c["card"].get("ticker") != ticker: return None, f"論點卡 {item.get('card_id')} 是 {c['card'].get('ticker')} 的, 不是 {ticker}"
        if not c["ok"]: return None, "論點卡未通過: " + "; ".join(c["problems"])
        if c["card"].get("proposed_action") != action: return None, f"論點卡建議 {c['card'].get('proposed_action')} 與動作 {action} 不符"
        return c, ""

    # ---------------- LIFT (先解除, 釋出同時生效名額)
    for it in _items(proposal, "lift"):
        t = it.get("ticker")
        if t not in remaining: rej.append(("LIFT", t, "沒有生效中的限制可解除")); continue
        c, why = card_for(it, t, "LIFT")
        if c is None: rej.append(("LIFT", t, why)); continue
        if not c["info"]["primary_known_time"]: rej.append(("LIFT", t, "解除需要窗口內、時間已知的一手文件")); continue
        acc["LIFT"].append(dict(ticker=t, card_id=it["card_id"], event_id=c["info"]["event_id"])); remaining.pop(t)
    n_active = len(remaining)
    # ---------------- B
    frac = cfg["layer_B"]["reduce_max_fraction"]
    for it in _items(proposal, "layer_B"):
        t, act = it.get("ticker"), it.get("action")
        if t not in held: rej.append(("B", t, "不是現有持股")); continue
        if act == "HOLD": continue
        if act not in ("REDUCE", "EXIT_REVIEW"): rej.append(("B", t, f"動作 {act} 不在允許集合")); continue
        c, why = card_for(it, t, act)
        if c is None: rej.append(("B", t, why)); continue
        if not c["info"]["primary"]: rej.append(("B", t, "只有新聞, 減碼/出場需要一手證據")); continue
        if not c["info"]["primary_known_time"]: rej.append(("B", t, "一手證據時間不明或不在事件窗口")); continue
        eid = c["info"]["event_id"]
        if any(b["ticker"] == t for b in acc["B"]): rej.append(("B", t, "同一股票重複提案")); continue
        ex = remaining.get(t); replaces = None
        if ex is not None:
            up = ex["kind"] == "NO_ADD" or (ex["kind"] == "CAP" and act == "EXIT_REVIEW")     # 升級: 暫緩買進 → 減碼/出場, 減碼 → 出場
            if up and ex.get("event_id") != eid: replaces = ex.get("event_id")
            else: rej.append(("B", t, f"已有生效中限制 {ex['kind']} (程式自動延續; 升級只限不同事件)")); continue
        if act == "REDUCE" and math.floor(held[t] // LOT * LOT * frac / LOT) == 0: rej.append(("B", t, f"持有 {held[t]} 股, 減碼 {frac:.0%} 不足一張")); continue
        if ex is None and n_active >= R["max_active"]: rej.append(("B", t, f"同時生效限制上限 {R['max_active']} 檔已滿 (未解風險)")); continue
        acc["B"].append(dict(ticker=t, action=act, card_id=it["card_id"], event_id=eid, replaces=replaces))
        if ex is None: n_active += 1
    # ---------------- A
    capA = cfg["layer_A"]["max_codes_per_trade_date"]
    strength = lambda it: -STRENGTH.get((cards.get(it.get("card_id")) or {}).get("card", {}).get("evidence_strength"), 0)
    for it in sorted(_items(proposal, "layer_A"), key=strength):
        t = it.get("ticker")
        if t not in cands and t not in ctx.get("pending_buys", []): rej.append(("A", t, "不是 F4 待買或候選前 K 名")); continue
        c, why = card_for(it, t, "VETO_BUY")
        if c is None: rej.append(("A", t, why)); continue
        if STRENGTH.get(c["card"].get("evidence_strength"), 0) < 1: rej.append(("A", t, "證據強度 weak 不足以暫緩買進")); continue
        if t in remaining or any(b["ticker"] == t for b in acc["B"]) or any(a["ticker"] == t for a in acc["A"]):
            rej.append(("A", t, "已有生效中限制 (程式自動延續)")); continue
        if t not in q["A_codes"] and len(q["A_codes"]) >= capA: rej.append(("A", t, f"超過每日 {capA} 檔上限 (已用 {q['A_codes']})")); continue
        if t not in q["A_codes"]: q["A_codes"].append(t)
        persist = n_active < R["max_active"]
        acc["A"].append(dict(ticker=t, card_id=it["card_id"], event_id=c["info"]["event_id"], persist=persist))
        if persist: n_active += 1
    return dict(accepted=acc, rejected=[dict(layer=a, item=b, reason=c) for a, b, c in rej],
                cards={k: dict(ok=v["ok"], problems=v["problems"], ticker=v["card"].get("ticker"), action=v["card"].get("proposed_action"),
                               event_id=v["info"].get("event_id")) for k, v in cards.items()},
                quota_after=q)
