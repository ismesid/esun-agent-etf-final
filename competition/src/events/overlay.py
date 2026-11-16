"""
事件層與既有引擎的接合 (每次 daily.run 呼叫一次)。
  1. 同一份快照建立 F4 基線脈絡: 候選排序 (candidate_order)、目標名單、待買、純 F4 委託 fo0
  2. validate → 今日核准的 A / B / LIFT (只有代號與動作類別)
  3. 持久限制 (restrict): 生效中限制 − 今日解除 − 被升級取代者 + 今日核准 → plan_day 依規則算股數 → Overlay
  4. 三個方案, 各自跑既有 decide + D-Plan (含事件寫入) + 自檢 + AS 檢查:
       F4 = 純 F4 (只供對照); R = F4 + 生效中限制 (不含今日新提案); AI = R + 今日核准 (依 --layers)
  5. 回退: 研究失敗/無提案 → AI 方案即 R (DEGRADED); AI 未通過檢查 → R (DEGRADED); R 也未通過 → 純 F4 (DEGRADED,
     會買回被限制的股票; 使用者 10/24 決定由程式自動退, 不由人現場決定); 純 F4 也不過 → BLOCKED (程式錯誤)。
  6. 送出的方案決定隔日的持久限制: enabled 且送出 AI 方案 → 寫 restrictions_delta.json (mode=enabled); 其餘只留紀錄 (不累加)
"""
from __future__ import annotations
import copy, json, os
import numpy as np
from ..engine.decide import decide, target_weights, candidate_order
from . import config as C, store as ST, validate as V, restrict as RS

VARIANTS = ("F4", "R", "AI")
LABEL = {"NO_ADD": "暫緩買進 (不得新增或加碼)", "CAP": "事件減碼 (持股上限)", "EXIT": "事件出場 (不得買回)"}


def baseline_context(snap, st, cfg, fo0, K=40):
    codes = list(snap.codes); ix = {c: k for k, c in enumerate(codes)}
    order = candidate_order(snap, cfg)
    score_rank = {snap.codes[j]: k + 1 for k, j in enumerate(np.argsort(-np.where(snap.eligible & np.isfinite(snap.score), snap.score, -np.inf), kind="stable"))
                  if snap.eligible[j] and np.isfinite(snap.score[j])}
    def legal(c):
        j = ix[c]
        return bool(snap.eligible[j] and not snap.halt[j] and np.isfinite(snap.close[j]) and snap.bounds_from[j] < 2)
    cands = [dict(code=c, cand_rank=k + 1, score_rank=score_rank.get(c), legal=legal(c)) for k, c in enumerate(order[:K])]
    held = {c: int(q) for c, q in st.shares.items() if q > 0}
    tw, _ = target_weights(snap, [ix[c] for c in held if c in ix], cfg, n=max(cfg.n_min, cfg.n))
    pend = sorted({o["ticker"] for o in fo0.orders if o["side"] == "BUY"})
    return dict(candidates=cands, target=[codes[j] for j in (tw or {})], held=held, pending_buys=pend)


def after_shares(st, fo):
    out = dict(st.shares)
    for o in fo.orders: out[o["ticker"]] = out.get(o["ticker"], 0) + (o["shares"] if o["side"] == "BUY" else -o["shares"])
    return out


def run_overlay(*, snap, st, cfg, fo0, nav, close, up, trade_date, research, mode, layers, out_dir, TD, active,
                dplan_builder, self_check, as_check, quota_root=None):
    """research: dict(ok, proposal, pack, meta, error) 或 None; active: 生效中限制 (restrict.fold)。回傳 summary dict"""
    ecfg = C.load(); rcfg = C.restrict_cfg(ecfg); os.makedirs(out_dir, exist_ok=True)
    ctx = baseline_context(snap, st, cfg, fo0, K=ecfg["candidate_top_k"])
    summ = dict(mode=mode, layers=list(layers), status="OK", notes=[], research_ok=bool(research and research.get("ok")),
                active=[r["ticker"] + ":" + r["kind"] for r in active])
    acc, rej, cards = dict(A=[], B=[], LIFT=[]), [], {}
    if not summ["research_ok"]:
        summ.update(status="DEGRADED"); summ["notes"].append(f"事件研究不可用: {(research or {}).get('error', 'no research')}; AI 方案 = F4 + 生效中限制")
    else:
        pack = research["pack"]
        q = ST.load_quota(mode, trade_date, quota_root)
        val = V.validate(research["proposal"], pack, ctx, cfg=ecfg, quota=q, active=active, trade_date=trade_date, cutoff=pack["cutoff"])
        acc, rej = val["accepted"], val["rejected"]
        if "B" not in layers:
            rej += [dict(layer="B", item=b["ticker"], reason="第二層未開 (--layers)") for b in acc["B"]]; acc = dict(acc, B=[])
        if any(not str(v).startswith(("OK", "EMPTY")) for v in pack["official_coverage"].values()):
            summ["status"] = "DEGRADED"; summ["notes"].append("官方事件來源不完整 (見 official_coverage)")
        q2 = val["quota_after"]; q2.setdefault("runs", []).append(dict(at=C.now().isoformat(), pack_hash=pack["pack_hash"]))
        ST.save_quota(q2, mode, trade_date, quota_root)
        cards = {c.get("card_id"): c for c in research["proposal"].get("cards", []) if isinstance(c, dict)}
        json.dump({k: v for k, v in val.items() if k != "quota_after"}, open(os.path.join(out_dir, "validation.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1, default=str)
    # 持久限制
    lifted = {x["ticker"] for x in acc["LIFT"]}
    replaced = {b["ticker"] for b in acc["B"] if b["replaces"]}
    held = {c: int(q) for c, q in st.shares.items() if q > 0}
    facts = lambda it: RS.facts_snapshot(cards.get(it["card_id"], {}), research["pack"]) if summ["research_ok"] else []
    new = [RS.new_restriction(b, "EXIT" if b["action"] == "EXIT_REVIEW" else "CAP", trade_date=trade_date, TD=TD, cfg=rcfg, held=held, facts=facts(b))
           for b in acc["B"]]
    new += [dict(RS.new_restriction(a, "NO_ADD", trade_date=trade_date, TD=TD, cfg=rcfg, held=held, facts=facts(a)), persist=a["persist"]) for a in acc["A"]]
    carried = [r for r in active if r["ticker"] not in lifted | replaced]
    base_after = after_shares(st, fo0)
    plans = {}
    for name, rs in (("R", list(active)), ("AI", carried + new)):
        ov, plan = RS.plan_day(rs, held=st.shares, base_after=base_after, up=up, nav=nav, cfg=rcfg)
        plans[name] = dict(restrictions=rs, plan=plan, fo=fo0 if ov.empty() else decide(snap, st, cfg, overlay=ov))
    plans["F4"] = dict(restrictions=[], plan={}, fo=fo0)
    res = {}
    for name in VARIANTS:
        p = plans[name]
        doc = dplan_builder(p["fo"])
        if name != "F4":
            doc = enrich_doc(doc, restrictions=p["restrictions"], plan=p["plan"], lifts=acc["LIFT"] if name == "AI" else [], cards=cards,
                             research=research, variant=name, fo0=fo0, fo=p["fo"], n_rejected=len(rej), rcfg=rcfg)
        chk = self_check(doc); asr = as_check(p["fo"])
        res[name] = dict(ok=all(b for _, b, _ in chk) and asr.get("ok", True), checks=[dict(check=a, ok=bool(b), detail=c) for a, b, c in chk], as_=asr,
                         n_orders=len(p["fo"].orders), orders_sha256=p["fo"].sha256, est_cash=p["fo"].evidence.get("est_cash_ratio"),
                         holdings=sorted(c for c, q in after_shares(st, p["fo"]).items() if q > 0), fo=p["fo"], doc=doc)
    chosen = "AI" if res["AI"]["ok"] else "R" if res["R"]["ok"] else "F4" if res["F4"]["ok"] else None
    if chosen == "R":
        summ["status"] = "DEGRADED"; summ["notes"].append("AI 方案未通過檢查 → 改用 F4 + 生效中限制 (今日新提案不採用)")
    elif chosen == "F4":                               # 使用者 10/24 決定: 預先寫定的規則, 不由人現場挑方案
        summ["status"] = "DEGRADED"; summ["notes"].append("AI 方案與 F4 + 生效中限制都未通過檢查 → 依預定規則改用純 F4 (被限制的股票今天可能被買回; 限制明天照常延續)")
    elif chosen is None:
        summ["status"] = "BLOCKED"; summ["notes"].append("連純 F4 也未通過檢查 → BLOCKED (程式錯誤, 不得上傳)")
    summ.update(ai_variant=chosen, accepted=acc, rejected=rej, plan=plans[chosen]["plan"] if chosen else {})
    base = set(res["F4"]["holdings"])
    summ["variants"] = {k: dict({kk: vv for kk, vv in v.items() if kk not in ("fo", "doc")},
                                vs_F4=dict(added=sorted(set(v["holdings"]) - base), removed=sorted(base - set(v["holdings"])),
                                           changed_orders=sorted({o["ticker"] for o in v["fo"].orders} ^ {o["ticker"] for o in fo0.orders})))
                        for k, v in res.items()}
    delta = dict(trade_date=trade_date, mode=mode if chosen == "AI" else f"{mode}:{chosen}", variant=chosen,
                 new=new if chosen == "AI" else [], lifted=sorted(lifted) if chosen == "AI" else [])
    json.dump(delta, open(os.path.join(out_dir, "restrictions_delta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(plans[chosen]["restrictions"] if chosen else [], open(os.path.join(out_dir, "restrictions.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, v in res.items():
        json.dump(dict(orders=v["fo"].orders, sha256=v["fo"].sha256), open(os.path.join(out_dir, f"orders_{k}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    summ["_docs"] = {k: v["doc"] for k, v in res.items()}
    summ["_fos"] = {k: v["fo"] for k, v in res.items()}
    summ["_enrich"] = {k: (lambda d, _k=k: enrich_doc(d, restrictions=plans[_k]["restrictions"], plan=plans[_k]["plan"], lifts=acc["LIFT"] if _k == "AI" else [],
                                                      cards=cards, research=research, variant=_k, fo0=fo0, fo=plans[_k]["fo"], n_rejected=len(rej), rcfg=rcfg))
                       for k in ("R", "AI")}
    return summ


def _auth(f):
    if f["source_type"] == "news": return "media"
    return "twse" if f["publisher"].startswith("twse_") else "tpex" if f["publisher"].startswith("tpex_") else "other"


def enrich_doc(doc, *, restrictions, plan, lifts, cards, research, variant, fo0, fo, n_rejected, rcfg):
    """把今日生效的事件限制寫進 D-Plan (來源 → 觀察 → 推論 → 決策/不交易)。引用限制建立當天的事實快照 (原文件不在今日證據包也能引用)。
    不改委託與任何數字; 受事件影響的委託, 其規則說明改寫為事件說明 (避免寫出不實的 F4 觸發理由)。"""
    d = copy.deepcopy(doc)
    if not restrictions and not lifts: return d
    src_of = {}
    def src(f):
        k = (f["url"], f["source_id"])
        if k in src_of: return src_of[k]
        if len(d["sources"]) >= 50: return None
        sid = f"S{len(d['sources']) + 1}"; t = f.get("published_at") or f["first_seen_at"]
        d["sources"].append(dict(source_id=sid, authority=_auth(f), url=f["url"], name=f"{f['publisher']}: {f.get('title', '')}"[:300],
                                 content_as_of=t, fetched_at=f["first_seen_at"], **({"published_at": f["published_at"]} if f.get("published_at") else {})))
        src_of[k] = sid; return sid
    dec_by = {x["ticker"]: x for x in d["decisions"]}; ntd_by = {x["ticker"]: x for x in d["no_trade_decisions"]}
    inf_by = {x["inf_id"]: x for x in d["inferences"]}
    base_orders = {o["ticker"] for o in fo0.orders}
    items = [(r, None) for r in restrictions] + [(None, x) for x in lifts]
    lift_facts = {x["ticker"]: RS.facts_snapshot(cards.get(x["card_id"], {}), research["pack"]) for x in lifts} if lifts else {}
    for r, lf in items:
        c = (r or lf)["ticker"]; fs = (r["facts"] if r else lift_facts.get(c, []))[:3]
        refs = [s for s in (src(f) for f in fs) if s]
        if not refs or len(d["observations"]) >= 100 or len(d["inferences"]) >= 60: continue
        pub = (fs[0].get("published_at") or fs[0]["first_seen_at"])[:10].replace("-", "")
        oid = f"O{len(d['observations']) + 1}"
        head = f"{c} 解除事件限制" if lf else f"{c} 事件限制 {r['kind']} (設定 {r['set_on']}, 到期 {r['expires_on']}, 事件 {r.get('event_id')})"
        d["observations"].append(dict(obs_id=oid, source_ref=refs[:10], topic="corporate_event",
                                      statement=(head + ": " + "; ".join(f"「{f['quote']}」" for f in fs))[:500], values={"published_yyyymmdd": float(pub)}))
        p = plan.get(c)
        if lf:
            logic = f"驗證器核准解除 {c} 的事件限制: 窗口內有新的一手文件 (見觀察 {oid})。之後恢復 F4 規則, 股數由規則引擎計算。"
            label = "解除事件限制"
        else:
            if r["kind"] == "NO_ADD": eff = "不得新增或加碼, 持有中不因此被賣"
            elif r["kind"] == "CAP": eff = f"持股上限 {r['target_shares']:,} 股 (設定日整張持股賣出至多 {rcfg['reduce_max_fraction']:.0%}), 不得加碼"
            else: eff = "目標 0 股, 不得被選入或買回"
            if p and p["event_sell"] > 0:
                eff += f"; 今日事件賣出 {p['event_sell']:,} 股, 委託後 {p['final']:,} 股" + (
                    f" (受每日事件賣出上限 {rcfg['daily_event_sell_cap_nav']:.0%} 淨值限制, 剩餘部位次日續賣)" if p["partial"] else "")
            span = f"有效至 {r['expires_on']}" if r.get("persist", True) else "同時生效上限已滿, 只當天有效"
            logic = (f"事件層{'持久' if r.get('persist', True) else ''}限制 ({'第一層 A' if r['origin'] == 'A' else '第二層 B'}, {r['set_on']} 由驗證器依觀察 {oid} 的引文核准, {span}): "
                     f"{eff}。AI 只提供事件研究與引文, 股數由規則引擎計算。")
            label = LABEL[r["kind"]]
        cd = cards.get((lf or {}).get("card_id") or (r or {}).get("card_id")) if (lf or (r and r["set_on"] == d["trade_date"])) else None
        ce = (cd or {}).get("counter_evidence") if isinstance((cd or {}).get("counter_evidence"), str) else None
        iid = f"I{len(d['inferences']) + 1}"
        d["inferences"].append(dict(inf_id=iid, premise_refs=[oid], logic=logic[:1000], conclusion=f"{c} {label}"[:300],
                                    counter_evidence=(ce or "限制到期, 或出現證明事件解除的一手文件時, 恢復 F4 規則")[:500]))
        if c in dec_by:
            x = dec_by[c]; old = x["inference_refs"][0]
            if not lf and (p and p["event_sell"] > 0 or c in base_orders) and old in inf_by:   # 該筆委託的股數由事件限制決定 → 改寫規則說明
                inf_by[old]["logic"] = (f"本筆委託受事件層限制影響 ({label}, 見 {iid}); 股數依官方公式與限制規則計算, 不是 F4 規則的一般觸發。")[:1000]
            x["inference_refs"] = [iid] + [i for i in x["inference_refs"] if i != iid][:7]
        elif c in ntd_by:
            if c in base_orders:                                                    # 純 F4 本來要交易, 被事件限制擋下 → 理由改為事件
                ntd_by[c]["reason_refs"] = [iid]; ntd_by[c]["reason"] = f"Agent 事件層: {label}"[:300]
            else:                                                                   # 純 F4 本來就不動 → 保留原理由, 附上生效中的限制
                ntd_by[c]["reason_refs"] = (ntd_by[c]["reason_refs"] + [iid])[-5:]
        elif not lf and len(d["no_trade_decisions"]) < 30:
            d["no_trade_decisions"].append(dict(ticker=c, reason_refs=[iid], reason=f"Agent 事件層: {label}"[:300])); ntd_by[c] = d["no_trade_decisions"][-1]
    n_new = sum(1 for r in restrictions if r["set_on"] == d["trade_date"])
    add = (f" Agent 事件層 ({variant}): 生效限制 {len(restrictions) - n_new} 檔延續、今日新增 {n_new} 檔、解除 {len(lifts)} 檔; 驗證器拒絕 {n_rejected} 項。"
           "AI 只提供事件研究與引文; 權重、股數與風控由規則引擎計算。")
    d["market_view"]["logic"] = (d["market_view"]["logic"] + add)[:1000]
    md = d["agent_metadata"]; meta = (research or {}).get("meta") or {}
    md["model_provider"] = "anthropic"
    md["model_version"] = f"{(meta.get('llm') or {}).get('served_model') or C.load()['model']} + rule engine"[:60]
    return d
