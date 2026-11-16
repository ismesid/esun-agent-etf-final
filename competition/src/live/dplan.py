"""
D-Plan v4.3 產生與自檢 (Phase 6.5)。同一份結構化決策 (FrozenOrders) 產生委託、決策、推論與文字;
文字為固定模板 (無 LLM), 不得修改股數、權重或重新決策。
自檢 (指南「提交前自我檢查」+ schema): reference chain、官方公式重算委託、posture/現金區間、持股與權重限制、覆蓋、檔名、schema 4.3。
"""
from __future__ import annotations
import json, math, os
import numpy as np
from .flags import NOTICE_DAYS

RV = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCHEMA = os.path.join(RV, "evidence", "official_1018", "D-Plan.schema_v4.3.json")
LOT = 1000
FNAME = {"DY": "殖利率(%)", "F_HOLD": "外資持股比率(%)", "REV_YOY_Z": "營收驚喜z", "CNTD60": "60日上漲減下跌天數比"}
ZNAME = {"DY": "殖利率", "F_HOLD": "外資持股", "REV_YOY_Z": "營收驚喜", "CNTD60": "60日趨勢"}
MKT = {"twse": "證交所", "tpex": "櫃買中心"}


def ts(d, hm="13:30:00"):
    return f"{d}T{hm}+08:00"


def order_trigger(action, c0, w, cash_ratio, cfg, is2330, s=1.0):
    """這筆委託是 engine.decide 的哪一條規則觸發的 (引擎不輸出, 由現權重 c0、宣告權重 w、前日現金比、預算縮放 s 反推):
    new 新進 / exit 出清 / cap 超過上限觸發值 / rebalance 偏離超過交易門檻 / cash_topup 現金過多補足低配 / unknown"""
    if action == "BUY": return "new"
    if action == "SELL_ALL": return "exit"
    t0 = c0 + (w - c0) / s if (w > c0 and 0 < s < 1) else w              # 買進權重增量被預算縮放前的目標
    if c0 > (cfg.trig_2330 if is2330 else cfg.trig_other): return "cap"
    if abs(t0 - c0) > cfg.rebal_threshold: return "rebalance"
    if action == "ADD" and cash_ratio > cfg.cash_topup: return "cash_topup"   # decide: 現金扣除其他調整後仍 > cash_topup 才補足, 只會加碼
    return "unknown"


def _drivers(f, fweights):
    """(分數主要來自哪些因子, 最弱的因子): 以凍結權重 × 可選池內 z 排序"""
    con = {k: fweights[k] * f[f"z_{k}"] for k in (fweights or {}) if f.get(f"z_{k}") is not None and np.isfinite(f[f"z_{k}"])}
    if not con: return "", ""
    top = [k for k in sorted(con, key=con.get, reverse=True) if con[k] > 0][:2]
    low = min(con, key=con.get)
    pos = ("分數主要來自 " + "、".join(f"{ZNAME[k]} z {f['z_' + k]:+.2f}" for k in top)) if top else "四個因子都低於可選池中位數"
    return pos, (f"{ZNAME[low]} 偏弱 (z {f['z_' + low]:+.2f})" if con[low] < 0 else "")


def build(*, team_id, trade_date, asof, fo, held, cash, nav, close, factors, ranks, n_pool, cfg, sources, market, code_version,
          run_started_at, run_completed_at, fweights=None, theme="AI 供應鏈與高股利價值兼具的台股多因子 ETF", flags=None):
    """held: {code: shares}; close: {code: 前日收盤}; factors: {code: {DY,F_HOLD,REV_YOY_Z,CNTD60,score, z_<因子>}}; ranks: {code: rank}
    sources: list of dict(source_id, authority, url, name, content_as_of, fetched_at, kind); market: dict of numeric market obs
    fweights: 凍結的因子權重 (合計 1), 用來說明分數主要來自哪些因子
    flags: 交易標的中被交易所標記注意／處置的 {code: [公告]} (flags.exchange_flags); None = 清單未取得 → 不揭露。只寫進事實與反方證據, 不影響委託"""
    S = [dict(source_id=s["source_id"], authority=s["authority"], url=s["url"], name=s["name"][:300],
              content_as_of=s["content_as_of"], fetched_at=s["fetched_at"]) for s in sources]
    by_kind = {}
    for s in sources: by_kind.setdefault(s["kind"], []).append(s["source_id"])
    obs, infs, decs, ntds, ords = [], [], [], [], []
    o_mkt = "O1"
    obs.append(dict(obs_id=o_mkt, source_ref=(by_kind.get("quotes", []) + by_kind.get("tej", []) or [S[0]["source_id"]])[:10], topic="tw_market",
                    statement=f"可選池 {n_pool} 檔: 受限市值加權近 20 日報酬 {market['capw_ret20'] * 100:.2f}%, 前日上漲家數比 {market['up_share'] * 100:.1f}%",
                    values={"capw_ret20_pct": round(market["capw_ret20"] * 100, 4), "up_share_pct": round(market["up_share"] * 100, 2), "pool_size": float(n_pool)}))
    # 前日帳戶 (資料包; 首日 = 全現金): 理由裡的現權重、現金比引用這筆
    o_port = f"O{len(obs) + 1}"; n_held = sum(1 for q in held.values() if q > 0); cash_pct = cash / nav * 100
    obs.append(dict(obs_id=o_port, source_ref=(by_kind.get("datapack") or by_kind.get("quotes") or [S[0]["source_id"]])[:10], topic="portfolio",
                    statement=(f"前日帳戶: 淨值 {nav:,.0f} 元, 現金 {cash:,.0f} 元 (占 {cash_pct:.2f}%), 持股 {n_held} 檔" if n_held else
                               f"首日: 全現金 {cash:,.0f} 元, 尚無持股"),
                    values={"nav": round(float(nav), 2), "cash": round(float(cash), 2), "cash_pct": round(cash_pct, 4), "n_holdings": float(n_held)}))
    stock_obs = {}
    universe = sorted(set(held) | {o["ticker"] for o in fo.orders})
    for c in universe:
        f = factors.get(c, {}); oid = f"O{len(obs) + 1}"
        vals = {k: round(float(f[k]), 6) for k in ("DY", "F_HOLD", "REV_YOY_Z", "CNTD60", "score") if k in f and f[k] is not None and np.isfinite(f[k])}
        vals |= {f"z_{k}": round(float(f[f"z_{k}"]), 4) for k in ZNAME if f.get(f"z_{k}") is not None and np.isfinite(f[f"z_{k}"])}
        vals["prev_close"] = float(close.get(c, float("nan"))) if np.isfinite(close.get(c, float("nan"))) else 0.0
        if c in ranks: vals["rank"] = float(ranks[c])
        if held.get(c, 0) > 0: vals["cur_weight_pct"] = round(held[c] * vals["prev_close"] / nav * 100, 4)
        parts = [f"{FNAME[k]} {vals[k]:.3f}" + (" (TEJ 每股現金股利 ÷ 前日收盤)" if k == "DY" else "") for k in ("DY", "F_HOLD", "REV_YOY_Z", "CNTD60") if k in vals]
        zs = [f"{ZNAME[k]} {vals['z_' + k]:+.2f}" for k in ZNAME if "z_" + k in vals]
        refs = sorted(set(sum([by_kind.get(k, []) for k in ("quotes", "foreign", "revenue", "tej")], [])))[:10]   # 殖利率官方表 (valuation) 只作監控, 不引用
        obs.append(dict(obs_id=oid, source_ref=refs or [S[0]["source_id"]], topic="stock_factors",
                        statement=f"{c} 前日收盤 {vals['prev_close']:g}" + (f", 前日權重 {vals['cur_weight_pct']:.2f}%" if "cur_weight_pct" in vals else "") + "; " +
                                  ("、".join(parts) if parts else "因子資料不足") + (f"; 可選池內 z: {'、'.join(zs)}" if zs else "") +
                                  (f"; 傾斜權重排名 {int(vals['rank'])}/{n_pool}" if "rank" in vals else "; 不在可選池"),
                        values=vals))
        stock_obs[c] = oid
    # 交易所注意／處置 (方案 A): 被標記的股票各一筆事實 + 全標的摘要; 寫進推論前提與反方證據, 委託不變
    flag_obs, flag_ce, o_flag = {}, {}, None
    if flags is not None:
        f_src = by_kind.get("flags", [])[:10] or [S[0]["source_id"]]
        for c in universe:
            evs = flags.get(c)
            if not evs: continue
            nt = [e for e in evs if e["kind"] == "notice"]; dp_ = [e for e in evs if e["kind"] == "disposal"]
            parts = ([f"近 {NOTICE_DAYS} 個交易日公布注意 {len(nt)} 次 ({'、'.join(e['date'] for e in nt)}), 最近一次: {nt[-1]['info']}"] if nt else []) + \
                    [f"處置期間 {e['disp_start']}～{e['disp_end']} ({e['date']} 公布: {e['info']})" for e in dp_]
            oid = f"O{len(obs) + 1}"; flag_obs[c] = oid
            own = [k for k in f_src if any(s["source_id"] == k and s["authority"] == evs[0]["market"] for s in S)]   # 只引用該檔所屬交易所的清單
            obs.append(dict(obs_id=oid, source_ref=own or f_src, topic="exchange_flag",
                            statement=f"{MKT[evs[0]['market']]}公告 {c} {evs[0]['name']}: {'; '.join(parts)}"[:500],
                            values={"n_notice_5d": float(len(nt)), "in_disposal": float(bool(dp_))}))
            flag_ce[c] = (f"{MKT[evs[0]['market']]}近期公布" + "、".join(k for k, v in (("注意", nt), ("處置", dp_)) if v) +
                          f" (最近 {max(e['date'] for e in evs)}), 近期交易達交易所的異常標準; 本 ETF 的交易規則不因交易所標記調整委託")
        n_nt = sum(1 for v in flags.values() if any(e["kind"] == "notice" for e in v))
        n_dp = sum(1 for v in flags.values() if any(e["kind"] == "disposal" for e in v))
        o_flag = f"O{len(obs) + 1}"
        obs.append(dict(obs_id=o_flag, source_ref=f_src, topic="exchange_flag_summary",
                        statement=f"交易所注意／處置 (資料日 {asof}): 交易標的中近 {NOTICE_DAYS} 個交易日被公布注意 {n_nt} 檔、處置中或當日公布處置 {n_dp} 檔; "
                                  f"本日持股與委託涉及 {len(flag_obs)} 檔" + (f" ({'、'.join(flag_obs)})" if flag_obs else ""),
                        values={"n_notice_5d": float(n_nt), "n_disposal": float(n_dp), "n_in_plan": float(len(flag_obs))}))
    # 共用推論: 不交易
    i_hold = "I1"
    infs.append(dict(inf_id=i_hold, premise_refs=[o_mkt, o_port], logic=f"依凍結規則 (λ={cfg.lam}, N={cfg.n}): 持股排名仍在前 N+{cfg.buffer_extra} 續抱緩衝內, 且目標權重與現權重差 ≤ {cfg.rebal_threshold * 100:.0f} 個百分點、未超過上限觸發值 → 不交易以節省成本",
                     conclusion="維持現有部位", counter_evidence=None))
    nav0 = nav
    dec_of = {}
    s_budget = float(fo.evidence.get("budget_scale", 1.0) or 1.0)
    for o in fo.orders:
        c = o["ticker"]; f = factors.get(c, {}); r = ranks.get(c)
        cw = held.get(c, 0) * close.get(c, 0) / nav0; w = o["target_weight"]
        keep_n = cfg.n + cfg.buffer_extra
        pos, weak = _drivers(f, fweights)
        rank_s = f"傾斜權重排名 {r}/{n_pool}" if r else "不在可選池"
        trig = order_trigger(o["action"], cw, w, cash / nav0, cfg, c == "2330", s=s_budget)
        if trig == "new":
            why = "; ".join(x for x in (f"{rank_s}, 進入目標 {cfg.n} 檔", pos, f"目標權重 {w * 100:.2f}% → 新建倉") if x)
        elif trig == "exit":
            why = ("不在可選池 → 依規則出清" if r is None else
                   f"目標權重 {w * 100:.2f}% 換算後不足一張 → 出清" if w > 0 else
                   f"傾斜權重排名 {r} 已跌出續抱緩衝 (前 {keep_n} 名) → 依規則出清" if r > keep_n else
                   f"傾斜權重排名 {r} 在續抱緩衝 (前 {keep_n} 名) 內, 但 {cfg.n} 檔名額已由排名更前的持股占滿 → 依規則出清") + (f"; {weak}" if weak else "")
        else:
            verb = "加碼" if o["action"] == "ADD" else "減碼"
            t0 = cw + (w - cw) / s_budget if (w > cw and 0 < s_budget < 1) else w
            head = {"cap": f"現權重 {cw * 100:.2f}% 超過上限觸發值 {(cfg.trig_2330 if c == '2330' else cfg.trig_other) * 100:.1f}% → 減碼到內部上限 {w * 100:.2f}%",
                    "rebalance": f"目標權重 {t0 * 100:.2f}% 與現權重 {cw * 100:.2f}% 相差 {abs(t0 - cw) * 100:.2f} 個百分點, 超過 {cfg.rebal_threshold * 100:.0f} 個百分點的交易門檻 → {verb}"
                                 + (f" (預算縮放後宣告 {w * 100:.2f}%)" if abs(t0 - w) > 1e-9 else ""),
                    "cash_topup": f"前日現金占淨值 {cash / nav0 * 100:.2f}%, 其他調整後仍高於 {cfg.cash_topup * 100:.0f}% → 依規則把低於目標權重的持股補足 (現權重 {cw * 100:.2f}% → 目標 {w * 100:.2f}%)",
                    }.get(trig, f"現權重 {cw * 100:.2f}% → 目標 {w * 100:.2f}% → {verb} (由已知數值無法判定觸發條件)")
            why = "; ".join(x for x in (head, rank_s, pos) if x)
        iid = f"I{len(infs) + 1}"
        dy_caveat = o["side"] == "BUY" and "殖利率 z +" in pos            # 只有殖利率是主要推力時, 這個已知弱點才相關
        ce = "; ".join(x for x in (weak, "殖利率因子在 2025–26 AI 多頭期間預測力轉弱 (已查看資料), 這檔的分數部分仰賴它" if dy_caveat else "", flag_ce.get(c, "")) if x)
        infs.append(dict(inf_id=iid, premise_refs=[stock_obs[c], o_port, o_mkt] + ([flag_obs[c]] if c in flag_obs else []), logic=why,
                         conclusion=f"{c} {o['action']} 至 {w * 100:.2f}%", counter_evidence=ce or None))
        did = f"D{len(decs) + 1}"; dec_of[c] = did
        decs.append(dict(decision_id=did, ticker=c, action=o["action"], target_weight=float(o["target_weight"]), inference_refs=[iid],
                         risk_check=f"目標 ≤ {'25' if c == '2330' else '10'}% 上限 (內部目標 {cfg.tcap_2330 * 100 if c == '2330' else cfg.tcap_other * 100:.1f}%)"))
        tgt = math.floor(o["target_weight"] * nav0 / close[c] / LOT + 1e-9) * LOT
        ords.append(dict(ticker=c, side=o["side"], shares=int(o["shares"]), decision_ref=did,
                         derivation_detail=f"target_shares = floor({o['target_weight']}×{nav0:,.0f} / {close[c]:g} / 1000)×1000 = {tgt:,}; 現持 {int(held.get(c, 0)):,} → {o['side']} {int(o['shares']):,}"[:300]))
    for c, q in sorted(held.items()):
        if q > 0 and c not in dec_of:
            refs = [i_hold]
            if c in flag_obs:                     # 被標記但不交易: 另立一筆推論, 交代標記與續抱的理由
                refs = [f"I{len(infs) + 1}"]
                infs.append(dict(inf_id=refs[0], premise_refs=[stock_obs[c], flag_obs[c], o_port],
                                 logic=f"依凍結規則續抱: 傾斜權重排名 {ranks.get(c, '—')}/{n_pool}, 仍在續抱緩衝內且權重偏離在無交易帶內; 交易所注意／處置不屬於本 ETF 宣告的交易規則, 只揭露、不調整",
                                 conclusion=f"{c} 維持現有部位", counter_evidence=flag_ce[c]))
            ntds.append(dict(ticker=c, reason_refs=refs, reason=f"傾斜權重排名 {ranks.get(c, '—')}, 權重偏離在無交易帶內"))
    est = fo.evidence["est_cash_ratio"]
    lo, hi = max(0.0, round(est - 0.01, 4)), min(0.25, round(est + 0.01, 4))
    lo = min(lo, max(0.0, est - 1e-4)); hi = max(hi, min(0.25, est + 1e-4))
    mv = dict(basis_refs=[o_mkt, o_port] + ([o_flag] if o_flag else []),
              logic=f"本 ETF 以凍結的四因子 (殖利率、外資持股、營收驚喜、60 日趨勢) 對受限市值基準做傾斜, 不做擇時; 市場資訊只用於描述 (近 20 日基準報酬 {market['capw_ret20'] * 100:.2f}%)。今日依規則調整 {len(ords)} 筆, 預估委託後現金 {est * 100:.2f}%"
                    + (f"; 交易所注意／處置只作風險揭露, 本日持股與委託涉及 {len(flag_obs)} 檔, 不因此調整委託" if o_flag else ""),
              regime="risk_on" if market["capw_ret20"] > 0.03 else "risk_off" if market["capw_ret20"] < -0.03 else "neutral",
              stance="neutral", posture=dict(net_exposure_intent=fo.evidence["posture"], target_cash_pct_range=[lo, hi]),
              counter_evidence="策略不依市場研判調整總曝險; 若基準連續大跌, 仍維持約 98% 投入", confidence=0.5)
    doc = {"schema_version": "4.3", "doc_type": "D-Plan", "team_id": team_id, "trade_date": trade_date, "sources": S, "observations": obs,
           "market_view": mv, "inferences": infs, "decisions": decs, "no_trade_decisions": ntds, "orders": ords,
           "agent_metadata": dict(model_provider="other", model_version="rule-engine remediation_v1 F4 (no LLM)", run_started_at=run_started_at,
                                  run_completed_at=run_completed_at, code_version=code_version)}
    return doc


def filename(team_id, trade_date):
    return f"D-Plan_{team_id}_{trade_date}.json"


def self_check(doc, *, nav, cash, held, close, cfg, fname=None, dp_close=None):
    """回傳 list of (check, ok, detail); 全部 ok 才可送出。dp_close: 資料包 holdings 的 {代號: close_price} (首日/回放無資料包 → None)"""
    from ..engine.market import tick_size
    out = []
    try:
        import jsonschema
        sch = json.load(open(SCHEMA, encoding="utf-8"))
        V = jsonschema.validators.validator_for(sch)
        errs = sorted(V(sch, format_checker=V.FORMAT_CHECKER).iter_errors(doc), key=lambda e: list(e.path))
        out.append(("schema_4.3", not errs, "; ".join(f"{list(e.path)}: {e.message}"[:160] for e in errs[:5])))
    except ImportError:
        out.append(("schema_4.3", False, "jsonschema not installed"))
    S = {s["source_id"] for s in doc["sources"]}; O = {o["obs_id"] for o in doc["observations"]}
    I = {i["inf_id"] for i in doc["inferences"]}; D = {d["decision_id"]: d for d in doc["decisions"]}
    chain = all(set(o["source_ref"]) <= S for o in doc["observations"]) and set(doc["market_view"]["basis_refs"]) <= O and \
            all(set(i["premise_refs"]) <= O for i in doc["inferences"]) and all(set(d["inference_refs"]) <= I for d in D.values()) and \
            all(set(n["reason_refs"]) <= I for n in doc["no_trade_decisions"]) and all(o["decision_ref"] in D for o in doc["orders"])
    out.append(("1_reference_chain", chain, ""))
    bad = []
    for o in doc["orders"]:
        d = D[o["decision_ref"]]; c = o["ticker"]
        tgt = math.floor(d["target_weight"] * nav / close[c] / LOT + 1e-9) * LOT
        whole = math.floor(held.get(c, 0) / LOT) * LOT
        q = tgt - whole
        if (o["side"] == "BUY" and q != o["shares"]) or (o["side"] == "SELL" and -q != o["shares"] and not (d["target_weight"] == 0 and o["shares"] == whole)):
            bad.append(c)
        if o["side"] == "SELL" and o["shares"] > held.get(c, 0): bad.append(c + ":oversell")
    out.append(("2_official_formula", not bad, ",".join(bad)))
    buy = sum(o["shares"] * close[o["ticker"]] for o in doc["orders"] if o["side"] == "BUY")
    sell = sum(o["shares"] * close[o["ticker"]] for o in doc["orders"] if o["side"] == "SELL")
    est_cash = cash + sell * (1 - cfg.sell_cost) - buy * (1 + cfg.buy_cost); est = est_cash / nav
    p = doc["market_view"]["posture"]; lo, hi = p["target_cash_pct_range"]; net = buy - sell
    pos_ok = (p["net_exposure_intent"] == "increase" and net > 0) or (p["net_exposure_intent"] == "reduce" and net < 0) or \
             (p["net_exposure_intent"] == "hold" and abs(net) <= 0.02 * nav)
    out.append(("3_posture_and_cash_range", pos_ok and lo - 1e-9 <= est <= hi + 1e-9 and lo <= hi, f"net={net / nav:.4f} est_cash={est:.4f} range=[{lo},{hi}]"))
    after = dict(held)
    for o in doc["orders"]:
        after[o["ticker"]] = after.get(o["ticker"], 0) + (o["shares"] if o["side"] == "BUY" else -o["shares"])
    n = sum(1 for q in after.values() if q > 0)
    w = {c: q * close[c] / nav for c, q in after.items() if q > 0}
    capok = all(x <= (0.25 if c == "2330" else 0.10) for c, x in w.items())
    out.append(("4_holdings_weights_cash", 20 <= n <= 30 and capok and 0 <= est < 0.25, f"n={n} max_w={max(w.values()) if w else 0:.4f} est_cash={est:.4f}"))
    out.append(("5_theme_consistency", True, "N/A: 主題以四因子規則定義, 無產業下限宣告"))
    fund = [d for d in D.values() if d.get("funding_for")]
    out.append(("6_funding_for", not fund, "未使用 funding_for" if not fund else "funding_for 需另行驗證缺口"))
    prev = {c for c, q in held.items() if q > 0}
    dt = {d["ticker"] for d in D.values()}; nt = [n_["ticker"] for n_ in doc["no_trade_decisions"]]
    cov = prev <= (dt | set(nt)) and not (dt & set(nt)) and len(nt) == len(set(nt))
    out.append(("7_coverage", cov, f"missing={sorted(prev - dt - set(nt))}"))
    if fname:
        out.append(("8_filename", fname == filename(doc["team_id"], doc["trade_date"]), fname))
    # 稽核 #5: 委託公式用的「前日收盤」(官方行情) 必須與資料包 close_price 一致 (差 ≤ 1 個升降單位), 否則前日淨值或股數會算錯
    held_codes = sorted(c for c, q in held.items() if q > 0)
    if dp_close is None or not held_codes:
        out.append(("9_datapack_close_match", True, "N/A: 無資料包持股可比對 (首日或回放)"))
    else:
        bad = [c for c in held_codes if dp_close.get(c) is None or c not in close
               or abs(float(dp_close[c]) - close[c]) > float(tick_size(close[c])) + 1e-9]
        out.append(("9_datapack_close_match", not bad,
                    "; ".join(f"{c}: 資料包 {dp_close.get(c)} vs 行情 {close.get(c)}" for c in bad[:10]) if bad else f"{len(held_codes)} 檔相符"))
    return out
