"""
每日 dry-run (Phase 6): DataPack + 官方資料 → snapshot → decide (共用引擎) → AS 檢查 → D-Plan v4.3 + 自檢 → runs/<trade_date>/<hash12>/
狀態:
  OK                所有來源齊全、自檢全過
  DEGRADED          部分因子來源缺 (該因子 z=0 或分數覆蓋不足 → 引擎 fallback: 不換股只做合規修正); 自檢全過才產生檔案
  BLOCKED_DATAPACK  DataPack 缺結算 / 交易日不符 → 不產生委託
  BLOCKED_PRICES    決策日收盤價或價格界限缺 → 不產生委託
  BLOCKED_POOL      可選池 < 官方名單的 70% (資料缺漏) → 不產生委託
  BLOCKED_SELFCHECK D-Plan 自檢未過 → 保存診斷, 不產生可送出檔
  BLOCKED_AS        任一 ETF、任一算法的預估 AS < 15% (官方門檻) → 不產生可送出檔
  BLOCKED_EVENTS    事件層 enabled: AI 方案與「F4 + 生效中限制」都未通過檢查 (不回到會買回被限制股票的純 F4) → 人工決定
冪等: input_hash = sha256(trade_date, asof, DataPack sha, 各來源 sha, code_version, 設定[, 事件層參數與生效中限制]); 已完成且相同 → 直接回傳舊結果
事件層 (src/events, --events shadow|enabled --layers A|A,B): 見 src/events/overlay.py; 不帶或 off → 與原 F4 完全相同
"""
from __future__ import annotations
import datetime as dt, glob, hashlib, json, os, time
import numpy as np, pandas as pd
from ..engine.decide import decide, EngineConfig, capped_weights
from ..engine.snapshot import Snapshot
from ..engine.market import limit_prices_from_ref
from ..compliance.active_share import benchmarks_from_snapshot, as_table
from . import feeds as F, factors as FX, datapack as DP, dplan as DPL, flags as FL

RV = FX.RV
RUNS = os.path.join(RV, "runs")
TEAM = "TEAM_11586"
CFG = EngineConfig(lam=1.0, n=22, robust_sell_failures=1)
AS_OFFICIAL, AS_BUFFER = 0.15, 0.20
MIN_POOL_SHARE = 0.70                 # 可選池少於官方名單的 70% → BLOCKED_POOL (正常約 149/150)
AS_SNAPSHOT_FRESH_DAYS, AS_SNAPSHOT_MAX_AGE_DAYS = 14, 45   # D4-2: 停抓 MoneyDJ 後沿用 10/16 資料日的快照到賽末 (11/27 = 42 日); 超過 14 日加註


def trading_days():
    cal = json.load(open(os.path.join(RV, "..", "audit_inlcude_bloombreg_2ndo", "evidence", "twse_holidaySchedule_115.json"), encoding="utf-8"))
    hol = {r[0] for r in cal["data"] if "開始交易" not in r[1] and "最後交易" not in r[1]}
    hol |= closures()                                   # 臨時休市 (颱風等), 不在證交所年度休市表
    P = _panel(); tej = [d for d in P["close"].index]
    extra = [d for d in pd.bdate_range("2026-01-01", "2026-12-31") if d.strftime("%Y-%m-%d") not in hol and d > tej[-1]]
    return pd.DatetimeIndex(list(tej) + extra)


def closures():
    """configs/calendar_closures.json 的臨時休市日 (依證交所正式公告手動登記)"""
    p = os.path.join(RV, "configs", "calendar_closures.json")
    return set(json.load(open(p, encoding="utf-8")).get("closed", [])) if os.path.exists(p) else set()


_P = None
def _panel():
    global _P
    if _P is None:
        from ..engine.data import load_panel
        _P = load_panel()
    return _P


def code_version():
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(RV, "src", "**", "*.py"), recursive=True) + glob.glob(os.path.join(RV, "configs", "*"))):
        h.update(os.path.relpath(p, RV).replace("\\", "/").encode()); h.update(open(p, "rb").read().replace(b"\r\n", b"\n"))   # 稽核 #7: CRLF/LF checkout 同版本
    return "rv1:" + h.hexdigest()[:12]


def official150():
    return list(pd.read_csv(os.path.join(RV, "..", "..", "factor_research", "official_universe_2026.csv"), dtype={"ticker": str}, encoding="utf-8-sig").ticker)


class Lock:
    def __init__(self, path, stale_s=1800):
        self.path, self.stale = path, stale_s
    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        if os.path.exists(self.path) and time.time() - os.path.getmtime(self.path) < self.stale:
            raise RuntimeError(f"another daily run holds the lock: {self.path}")
        open(self.path, "w").write(str(os.getpid())); return self
    def __exit__(self, *a):
        try: os.remove(self.path)
        except FileNotFoundError: pass


def build_inputs(asof, trade_date, *, live_from=None, offline=False, codes=None):
    """回傳 dict: snapshot 欄位、因子值、來源 meta、缺漏清單。live_from 之前用 TEJ, 之後用官方日資料"""
    P = _panel(); TD = trading_days(); asof = pd.Timestamp(asof)
    live_from = pd.Timestamp(live_from) if live_from else FX.TEJ_END + pd.Timedelta(days=1)
    codes = codes or official150()
    hist = TD[TD <= asof][-61:]                                     # CNTD60 需 60 個報酬
    rets, provs, miss = {}, [], []
    live = {}
    prev_df, prev_ex = None, None
    for d in TD[(TD >= min(live_from, asof)) & (TD <= asof)].union(TD[TD < live_from][-1:] if live_from <= asof else []):
        if d < live_from and d <= FX.TEJ_END:
            continue
        df, ex, pv, ms = FX.live_day(d.strftime("%Y-%m-%d"), offline=offline)
        live[d] = (df, ex); provs += pv; miss += [f"{d.date()}:{m}" for m in ms]
    # 報酬序列 (up/dn)
    R = pd.DataFrame(np.nan, index=hist, columns=codes)
    for k, d in enumerate(hist):
        if d < live_from or d not in live:
            if d in P["ret_adj"].index:
                R.loc[d] = P["ret_adj"].reindex(columns=codes).loc[d]
            continue
        df, ex = live[d]; prev = hist[k - 1] if k else None
        if prev is None: continue
        if prev in live:
            pdf, pex = live[prev]
            ref_t, _, _ = FX.twse_next_limits(pdf.close.reindex(codes), pex, d)
            ref_o = pdf.next_ref.reindex(codes)
            ref = ref_o.where(ref_o.notna(), ref_t)
        else:
            ref = P["close"].reindex(columns=codes).loc[prev] if prev in P["close"].index else pd.Series(np.nan, index=codes)
        R.loc[d] = (df.close.reindex(codes) / ref - 1).where(df.volume.reindex(codes) > 0, 0.0)
    up = (R > 1e-9).astype(float).where(R.notna()); dn = (R < -1e-9).astype(float).where(R.notna())
    cntd = (up.iloc[-60:].mean() - dn.iloc[-60:].mean()).where(up.iloc[-60:].notna().sum() == 60)
    # 決策日欄位
    if asof in live:
        df, ex = live[asof]
        close = df.close.reindex(codes); vol = df.volume.reindex(codes)
        # DY: TEJ 每股股利錨定 (最後一個 TEJ 日 ≤ 切換前) ÷ 官方收盤 (p6_parity: 6 週 Spearman 0.992; TWSE 殖利率口徑不同, 只作監控)
        anc = P["close"].index[P["close"].index < min(live_from, FX.TEJ_END + pd.Timedelta(days=1))][-1]
        dps = (P["dy"].loc[anc] * P["close"].loc[anc] / 100).reindex(codes)
        dy, fh = dps / close * 100, df.f_hold.reindex(codes)
        # 發行股數 (市值用): 上市股只來自 MI_QFIIS; 缺 → 沿用前一個有資料的官方日, 再缺 → TEJ 流通在外股數 (稽核 #1: 否則上市股全部不可選)
        issued = df.issued.reindex(codes)
        if (issued.isna() & close.notna()).any():
            n0 = int(issued.isna().sum())
            for d in sorted((x for x in live if x < asof), reverse=True):
                issued = issued.fillna(live[d][0].issued.reindex(codes))
            if "shares_k" in P:
                issued = issued.fillna(P["shares_k"].reindex(columns=codes).ffill().iloc[-1] * 1000)
            miss.append(f"issued_fallback:{n0 - int(issued.isna().sum())}")
        mcap = close * issued / 1e6
        inp_dy_twse = df.dy.reindex(codes)
        nxt = TD[TD > asof][0]
        ref_t, up_t, dn_t = FX.twse_next_limits(close, ex, nxt)
        up_px = df.next_up.reindex(codes).where(df.next_up.reindex(codes).notna(), up_t)
        dn_px = df.next_dn.reindex(codes).where(df.next_dn.reindex(codes).notna(), dn_t)
    else:
        close = P["close"].reindex(columns=codes).loc[asof]; vol = P["vol_k"].reindex(columns=codes).loc[asof] * 1000
        dy, fh = P["dy"].reindex(columns=codes).loc[asof], _tej_fhold().reindex(columns=codes).loc[asof]
        mcap = P["mcap_m"].reindex(columns=codes).loc[asof]
        W = pd.read_pickle(os.path.join(RV, "outputs", "p2_market_extra.pkl"))
        up_px = W["next_up"].reindex(columns=codes).loc[asof]; dn_px = W["next_dn"].reindex(columns=codes).loc[asof]
    # 營收
    rev, rprov = _rev_history(live_from, asof, offline); provs += rprov
    rz = FX.rev_yoy_z_asof(rev, [asof], codes).loc[asof]
    # 上市滿 120 交易日
    listed = P["listed"].reindex(columns=codes).fillna(False).sum() + sum(1 for d in live if d > FX.TEJ_END)
    halt = ~(vol > 0)
    elig = (~halt) & (listed >= 120) & close.notna() & (mcap > 0)
    fac = {"DY": dy, "F_HOLD": fh, "REV_YOY_Z": rz, "CNTD60": cntd}
    fac = {k: v.astype(float).astype("float32").astype(float) for k, v in fac.items()}     # 與研究同精度 (float32): 同值 tie 一致
    for k, v in fac.items():
        if v.where(elig).notna().mean() < 0.5: miss.append(f"factor_coverage_low:{k}")
    row = lambda v: pd.DataFrame([v.reindex(codes).to_numpy()], index=[asof], columns=codes)     # 共同索引, 避免對齊成 NaN
    S = FX.score_from_factors({k: row(v.astype(float)) for k, v in fac.items()}, row(elig.astype(bool)).astype(bool), FX.frozen_weights()).iloc[0]
    # 市場描述
    base = pd.Series(capped_weights(mcap.where(elig).fillna(0).to_numpy(), np.where(np.array(codes) == "2330", 0.25, 0.10)), index=codes)
    r20 = (1 + R.iloc[-20:].fillna(0)).prod() - 1
    market = dict(capw_ret20=float((base * r20).sum()), up_share=float((R.iloc[-1].where(elig) > 0).mean()))
    return dict(codes=codes, dy_twse_monitor=locals().get("inp_dy_twse"), close=close, halt=halt, mcap=mcap, elig=elig, score=S, up=up_px, dn=dn_px, factors=fac,
                provs=provs, missing=miss, market=market, live_days=[str(d.date()) for d in live])


_FH = None
def _tej_fhold():
    global _FH
    if _FH is None:
        from ..engine.data import V3R
        import sys
        cwd = os.getcwd(); os.chdir(V3R); sys.path.insert(0, V3R)
        from common import load_factors
        _FH = load_factors()["F_HOLD"]; os.chdir(cwd)
    return _FH


_REV = None
def _rev_history(live_from, asof, offline):
    """TEJ 月營收 (發布日 < 切換日) + 官方 OpenAPI 每日快照 (切換日 ≤ 可用日 ≤ asof, 只補 TEJ 沒有的月份) → (DataFrame, 來源 meta)"""
    global _REV
    if _REV is None: _REV = FX.load_tej_revenue_yoy()
    tej = _REV[_REV.rel < live_from]
    TD = trading_days()
    live, prov = FX.official_revenue(TD[(TD >= pd.Timestamp(live_from)) & (TD <= pd.Timestamp(asof))], offline=offline)
    if len(live):
        live = live[(live.rel <= pd.Timestamp(asof)) & (live.rel >= pd.Timestamp(live_from))]
        have = set(zip(tej.code, tej.ym))
        live = live[[(c, y) not in have for c, y in zip(live.code, live.ym)]]
    return pd.concat([tej[["code", "ym", "rel", "yoy"]], live[["code", "ym", "rel", "yoy"]] if len(live) else None], ignore_index=True), prov


def make_snapshot(inp, asof, trade_date, state_codes=()):
    codes = list(inp["codes"]) + [c for c in state_codes if c not in inp["codes"]]
    g = lambda s, fill=np.nan: s.reindex(codes).to_numpy(float) if s.dtype != bool else s.reindex(codes).fillna(fill).to_numpy(bool)
    close = inp["close"].reindex(codes).to_numpy(float)
    up, dn = inp["up"].reindex(codes).to_numpy(float), inp["dn"].reindex(codes).to_numpy(float)
    src = np.where(np.isfinite(up) & np.isfinite(dn), 0, 2)
    ro = lambda a: (lambda x: (x.setflags(write=False), x)[1])(np.array(a, copy=True))
    return Snapshot(asof=str(pd.Timestamp(asof).date()), trade_date=trade_date, codes=tuple(codes), close=ro(close),
                    close_stale=ro(~np.isfinite(close)), halt=ro(inp["halt"].reindex(codes).fillna(True).to_numpy(bool)),
                    mcap=ro(inp["mcap"].reindex(codes).to_numpy(float)), eligible=ro(inp["elig"].reindex(codes).fillna(False).to_numpy(bool)),
                    score=ro(inp["score"].reindex(codes).to_numpy(float)), up=ro(up), dn=ro(dn), bounds_from=ro(src), i2330=codes.index("2330"))


def tilt_ranks(snap, cfg, lam=None):
    """引擎選股用的名次 {代號: 1 起}: 與 engine.decide.target_weights 步驟 1 相同 (排序鍵 −基準受限市值權重×exp(λz), 再依代號)。
    D-Plan 理由要寫這個名次, 不是綜合分數名次 (稽核 #3)。engine/ 不改 (研究預登記凍結其雜湊), 一致性由 tests/test_live.py 檢查。"""
    from ..engine.decide import _avg_rank_pct
    lam = cfg.lam if lam is None else lam
    codes = np.array(snap.codes)
    U = np.where(snap.eligible & np.isfinite(snap.mcap) & (snap.mcap > 0) & np.isfinite(snap.close))[0]
    if not len(U): return {}
    base = capped_weights(snap.mcap[U], np.where(codes[U] == "2330", cfg.cap_2330, cfg.cap_other))
    s = snap.score[U]; have = np.isfinite(s); z = np.zeros(len(U))
    if have.sum() > 1: z[have] = (_avg_rank_pct(s[have]) - 0.5) / 0.2887
    order = U[np.lexsort((codes[U], -(base * np.exp(lam * z))))]
    return {str(codes[j]): k + 1 for k, j in enumerate(order)}


def sources_from_provs(provs, asof):
    seen, out = {}, []
    names = {"twse_quotes": ("quotes", "TWSE 每日收盤行情 MI_INDEX"), "tpex_quotes": ("quotes", "TPEx 上櫃股票行情 (含次日參考/漲跌停價)"),
             "twse_bwibbu": ("valuation", "TWSE 個股日本益比、殖利率及股價淨值比 BWIBBU_d (僅監控, 不進因子)"), "tpex_pe": ("valuation", "TPEx 上櫃股票本益比、殖利率、股價淨值比 (僅監控, 不進因子)"),
             "twse_qfiis": ("foreign", "TWSE 外資及陸資投資持股統計 MI_QFIIS"), "tpex_qfii": ("foreign", "TPEx 僑外資及陸資持股比例"),
             "twse_exright": ("corp_action", "TWSE 除權除息預告表 TWT48U"), "tpex_exright": ("corp_action", "TPEx 除權除息預告"),
             "twse_rev": ("revenue", "TWSE OpenAPI 上市公司每月營業收入彙總 t187ap05_L (每日快照)"), "tpex_rev": ("revenue", "TPEx OpenAPI 上櫃公司每月營業收入彙總 mopsfin_t187ap05_O (每日快照)"),
             "twse_notice": ("flags", "TWSE 公布注意有價證券資訊"), "twse_disposal": ("flags", "TWSE 公布處置有價證券資訊"),
             "tpex_notice": ("flags", "TPEx 公布注意股票資訊"), "tpex_disposal": ("flags", "TPEx 公布處置有價證券資訊")}
    for m in sorted(provs, key=lambda m: (m["source"], m["key"]), reverse=True):
        if m["source"] in seen: continue
        kind, nm = names[m["source"]]
        seen[m["source"]] = True
        key = m["key"]; cas = m["fetched_at"][:19] + "+08:00" if kind in ("revenue", "flags") else f"{key}T14:30:00+08:00"   # 營收、注意／處置 = 抓取當下的清單
        out.append(dict(source_id=f"S{len(out) + 1}", authority=m["authority"], url=m["url"], name=f"{nm} ({key})", content_as_of=cas,
                        fetched_at=m["fetched_at"][:19] + "+08:00", kind=kind))
    # 稽核 #8: 殖利率 = TEJ 每股現金股利 ÷ 收盤; 營收驚喜含 TEJ 月營收; 60 日趨勢含 TEJ 日報酬 → 一律列 TEJ (vendor) 並被因子事實引用
    out.append(dict(source_id=f"S{len(out) + 1}", authority="vendor", url="https://www.tej.com.tw/",
                    name=f"TEJ 台灣經濟新報 匯出資料 (≤ {FX.TEJ_END.date()}): 每股現金股利 (殖利率分子)、單月營收成長率 (營收驚喜)、日報酬 (60 日趨勢)",
                    content_as_of=f"{FX.TEJ_END.date()}T14:30:00+08:00", fetched_at="2026-10-16T16:21:00+08:00", kind="tej"))
    return out


def strategy_declared():
    """最近一次由 Agent 產生的 ETF 投資策略說明文件 (runs/strategy_doc/latest.json); 沒有 → None"""
    p = os.path.join(RUNS, "strategy_doc", "latest.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def active_share(fo, st, close, nav, trade_date):
    """委託後預估 AS (前日收盤估權重; ETF 快照取抓取日 ≤ 交易日的最新一份, 資料日 AS_SNAPSHOT_MAX_AGE_DAYS 日內)。
    回傳 dict(level=OK/BLOCKED/UNCHECKED, ok, mins, n_bench, snapshot, notes); 事件層各方案與正式流程共用"""
    after = dict(st.shares)
    for o in fo.orders: after[o["ticker"]] = after.get(o["ticker"], 0) + (o["shares"] if o["side"] == "BUY" else -o["shares"])
    w = {c: q * close.get(c, 0) / nav for c, q in after.items() if q > 0}
    from ..compliance.etf_snapshot import latest_snapshot
    snapdf, snapf = latest_snapshot(trade_date)                    # 只用「抓取日 ≤ 交易日」的快照
    benches, q = benchmarks_from_snapshot(snapdf, trade_date, max_age_days=AS_SNAPSHOT_MAX_AGE_DAYS) if snapdf is not None else ({}, None)
    out = dict(level="OK", mins=None, n_bench=len(benches), snapshot=os.path.relpath(snapf, RV) if snapf else None, notes=[])
    if benches and q is not None and len(q) and q["used"].any():
        d0 = pd.Timestamp(q.loc[q["used"], "content_as_of"].min()); age = (pd.Timestamp(trade_date) - d0).days
        if age > AS_SNAPSHOT_FRESH_DAYS:
            out["notes"].append(f"AS 使用 {d0.date()} 的 ETF 持股快照 ({age} 日前; MoneyDJ 已停用, 期限延長到 {AS_SNAPSHOT_MAX_AGE_DAYS} 日)")
    if benches:
        T_ = as_table(w, benches); mins = {m: float(T_[m].min()) for m in T_.columns if m != "etf"}
        out["mins"] = mins
        if not mins or any(not np.isfinite(v) for v in mins.values()):          # NaN 不得當成通過
            out["notes"].append(f"AS 計算出 NaN ({mins}): AS 未檢查"); out["level"] = "UNCHECKED"
        elif min(mins.values()) < AS_OFFICIAL: out["level"] = "BLOCKED"
        elif min(mins.values()) < AS_BUFFER: out["notes"].append("AS 低於內部緩衝 20%")
    else:
        out["notes"].append(f"ETF 快照缺或過期 (>{AS_SNAPSHOT_MAX_AGE_DAYS} 日): AS 未檢查"); out["level"] = "UNCHECKED"
    out["ok"] = out["level"] != "BLOCKED"
    return out


def _event_overlay(*, events, layers, phase, research_dir, replay_dir, snap, st, fo, nav, close, asof_s, trade_date, first_day, offline,
                   rdir, active, deltas, rnotes, builder, checker, as_check):
    from ..events import config as EC, overlay as EO, pipeline as EP, memory as MEM, store as ST
    mode, layers, note = EC.resolve_mode(events, layers)
    ecfg = EC.load(); rcfg = EC.restrict_cfg(ecfg); TD = trading_days()
    up = {c: float(snap.up[k]) for k, c in enumerate(snap.codes)}
    ctx = EO.baseline_context(snap, st, CFG, fo, K=ecfg["candidate_top_k"])
    baseline = dict(top=ctx["candidates"], held=ctx["held"], pending_buys=ctx["pending_buys"], target=ctx["target"])
    prev_td = str(TD[TD < pd.Timestamp(asof_s)][-1].date())
    memory = MEM.render(trade_date, active, deltas[-5:], ST.load_quota(mode, trade_date), cfg=rcfg, a_cap=ecfg["layer_A"]["max_codes_per_trade_date"])
    if research_dir:
        research = EP.load_dir(research_dir) or dict(ok=False, error=f"research_dir 不完整: {research_dir}")
    else:
        research = EP.research_with_deadline(EP.deadline_seconds(phase, ecfg), trade_date=trade_date, asof=asof_s, prev_trading_day=prev_td, baseline=baseline,
                                             first_day=first_day, memory=memory, phase=phase, offline=offline, replay_dir=replay_dir)
    odir = os.path.join(rdir, "event_overlay")
    ov = lambda rs: EO.run_overlay(snap=snap, st=st, cfg=CFG, fo0=fo, nav=nav, close=close, up=up, trade_date=trade_date, research=rs, mode=mode,
                                   layers=layers, out_dir=odir, TD=TD, active=active, dplan_builder=builder, self_check=checker, as_check=as_check)
    try:
        summ = ov(research)
    except Exception as e:  # noqa: BLE001 — 研究結果異常 (例如提案結構不對) → 當作研究失敗, 算「F4 + 生效中限制」, 不讓整晚交不出件 (10/24 稽核 D3)
        research = dict(ok=False, error=f"事件層處理研究結果時例外 {type(e).__name__}: {str(e)[:200]}", dir=research.get("dir"),
                        meta=dict(research.get("meta") or {}, ok=False))
        summ = ov(research)
    open(os.path.join(odir, "MEMORY.md"), "w", encoding="utf-8", newline="\n").write(memory)
    summ["notes"] = list(rnotes) + ([note] if note else []) + summ["notes"]
    summ["research_dir"] = os.path.relpath(research["dir"], RV) if research.get("dir") else None
    summ["research_meta"] = research.get("meta")
    ai = summ["ai_variant"]
    if ai:
        json.dump(summ["_docs"][ai], open(os.path.join(odir, ("AI_" if mode == "enabled" else "SHADOW_NOT_FOR_UPLOAD_") + DPL.filename(TEAM, trade_date)), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    enabled = mode == "enabled" and ai is not None
    summ["submittable_variant"] = ai if mode == "enabled" else "F4 (shadow: 待上傳檔為純 F4)"
    out = {k: v for k, v in summ.items() if not k.startswith("_")}
    json.dump(out, open(os.path.join(odir, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    return dict(summary=out, fo_main=summ["_fos"][ai] if enabled else fo, enrich=summ["_enrich"][ai] if enabled and ai != "F4" else None,
                mode=mode, blocked=mode == "enabled" and ai is None)


def run(trade_date, datapack_path=None, *, first_day=False, offline=False, live_from=None, force=False, out_root=RUNS, state_override=None, llm=False,
        events=None, layers=(), phase="draft", research_dir=None, replay_dir=None):
    started = dt.datetime.now(F.TZ).replace(microsecond=0)
    TD = trading_days(); t = pd.Timestamp(trade_date)
    if t not in TD: raise ValueError(f"{trade_date} 不是交易日")
    asof = TD[TD < t][-1]; asof_s = str(asof.date())
    # ---- DataPack
    if state_override is not None:
        st, dp_sha, dp_issues = state_override, "sha256:" + "0" * 64, ["state_override (replay)"]
    elif first_day:
        dp = DP.synthesize(DP.LedgerState(cash=1e9), TEAM, trade_date, None, {}); dp["_synthetic"] = "first_day_template"
        st, dp_sha, dp_issues = DP.to_state(dp), "sha256:first_day", []
    else:
        dp, dp_sha = DP.load(datapack_path)
        try:
            dp_issues = DP.validate(dp, TEAM, trade_date)
        except DP.DataPackBlocked as e:
            return _write_blocked(out_root, trade_date, "BLOCKED_DATAPACK", str(e))
        except DP.DataPackInvalid as e:
            return _write_blocked(out_root, trade_date, "BLOCKED_DATAPACK", f"invalid: {e}")
        st = DP.to_state(dp)
    if st.disqualified:
        return _write_blocked(out_root, trade_date, "BLOCKED_DATAPACK", "violations ≥ 3 (取消資格)")
    dp_close = None if (state_override is not None or first_day) else {h["code"]: h.get("close_price") for h in dp["holdings"]}
    with Lock(os.path.join(out_root, ".lock")):
        inp = build_inputs(asof, trade_date, live_from=live_from, offline=offline)
        try:                                      # 注意／處置只寫進 D-Plan 文字 (方案 A): 抓不到 → 不揭露, 只記 note, 狀態不變
            flg, fprov, flag_latest = FL.exchange_flags(asof, trade_date, TD, inp["codes"], offline=offline); flag_err = None
        except (F.FeedMissing, F.FeedError) as e:
            flg, fprov, flag_latest, flag_err = None, [], None, f"{type(e).__name__}: {str(e)[:120]}"
        cv = code_version()
        hk = dict(trade_date=trade_date, asof=asof_s, datapack=dp_sha, state=sorted(st.shares.items()), cash=round(st.cash, 2),
                  feeds=sorted(m["sha256"] for m in inp["provs"] + fprov), code_version=cv, cfg=str(CFG), live_from=str(live_from), llm=bool(llm))
        ev_on = bool(events and events != "off")
        if ev_on:                                         # 事件層參數與生效中限制只在啟用時進入雜湊 (off 時 decision_id 與不帶參數相同)
            from ..events import config as EC, restrict as RS
            rcfg = EC.restrict_cfg(); deltas, rnotes = RS.load_deltas(out_root, trade_date, rcfg)
            active = RS.fold(deltas, trade_date, TD, rcfg)
            hk.update(events=events, layers=list(layers or ()), phase=phase, research_dir=str(research_dir), restrictions=active)
        ih = hashlib.sha256(json.dumps(hk, sort_keys=True).encode()).hexdigest()
        rdir = os.path.join(out_root, trade_date, ih[:12])
        if os.path.exists(os.path.join(rdir, "result.json")) and not force:
            r = json.load(open(os.path.join(rdir, "result.json"), encoding="utf-8"))
            if not (r.get("event_overlay") or {}).get("research_failed"):     # 事件研究失敗的 run 不沿用: 重跑 = 重試研究
                r["reused"] = True; return r
        os.makedirs(rdir, exist_ok=True)
        from dataclasses import asdict
        json.dump(asdict(st), open(os.path.join(rdir, "state.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        snap = make_snapshot(inp, asof, trade_date, state_codes=st.shares.keys())
        status, notes = "OK", list(dp_issues)
        held_idx = [snap.codes.index(c) for c in st.shares]
        if any(not np.isfinite(snap.close[j]) for j in held_idx) or np.isfinite(snap.close).sum() < 100:
            status = "BLOCKED_PRICES"; notes.append("決策日收盤價缺 (持股或過半可選池)")
        if status == "OK" and inp["elig"].sum() < MIN_POOL_SHARE * len(inp["codes"]):
            status = "BLOCKED_POOL"; notes.append(f"可選池 {int(inp['elig'].sum())} 檔 < {MIN_POOL_SHARE:.0%} × {len(inp['codes'])} (資料缺漏, 不產生委託)")
        if inp["missing"]:
            status = "DEGRADED" if status == "OK" else status; notes += inp["missing"]
        if flag_err:
            notes.append(f"注意／處置清單未取得 ({flag_err}): D-Plan 不揭露此項, 委託不受影響")
        elif flag_latest and flag_latest < asof_s:
            notes.append(f"注意清單最新公告日 {flag_latest} 早於資料日 {asof_s}: 可能還沒公布, 稍後重跑 daily.cmd 會重抓")
        fo = decide(snap, st, CFG) if status not in ("BLOCKED_PRICES", "BLOCKED_POOL") else None
        res = dict(trade_date=trade_date, asof=asof_s, input_hash=ih, decision_id=f"{TEAM}-{trade_date}-{ih[:12]}", code_version=cv,
                   status=status, notes=notes, run_dir=os.path.relpath(rdir, RV))
        if fo is not None:
            close = {c: float(snap.close[k]) for k, c in enumerate(snap.codes) if np.isfinite(snap.close[k])}
            nav = st.nav_tradable or (st.cash + sum(q * close.get(c, 0) for c, q in st.shares.items()))
            fw = FX.frozen_weights(); fweights = {k: fw[k] / sum(fw.values()) for k in FX.FACTORS}
            zf = {k: (inp["factors"][k].where(inp["elig"]).rank(pct=True) - 0.5) / 0.2887 for k in FX.FACTORS}    # 與 score_from_factors 同口徑
            srcs = sources_from_provs(inp["provs"] + fprov, asof_s)
            if dp_close is not None:                     # 前日帳戶 (持股、現金) 來自資料包
                srcs.append(dict(source_id=f"S{len(srcs) + 1}", authority="other", url="https://esun-ai-challenge.tw/",
                                 name=f"主辦方資料包 DataPack_{trade_date} ({dp.get('as_of_date')} 結算的持股與現金" + ("; 賽前演練合成" if dp.get("_synthetic") else "") + ")",
                                 content_as_of=f"{asof_s}T14:30:00+08:00", fetched_at=dp.get("generated_at") or dt.datetime.now(F.TZ).replace(microsecond=0).isoformat(), kind="datapack"))

            def build_doc(f):                            # D-Plan 模板 (正式流程與事件層各方案共用)
                fb = f.evidence.get("fallback", "")
                ranks = {} if fb == "scores_missing_hold" else tilt_ranks(snap, CFG, lam=0.0 if fb == "scores_missing_build_lambda0" else None)
                facs = {c: {k: float(inp["factors"][k].get(c, np.nan)) for k in FX.FACTORS} | {"score": float(inp["score"].get(c, np.nan))}
                           | {f"z_{k}": float(zf[k].get(c, np.nan)) for k in FX.FACTORS} for c in set(st.shares) | {o["ticker"] for o in f.orders}}
                completed = dt.datetime.now(F.TZ).replace(microsecond=0)
                return DPL.build(team_id=TEAM, trade_date=trade_date, asof=asof_s, fo=f, held=st.shares, cash=st.cash, nav=nav, close=close,
                                 factors=facs, ranks=ranks, n_pool=int(snap.eligible.sum()), cfg=CFG, sources=srcs, market=inp["market"],
                                 code_version=cv, run_started_at=started.isoformat(), run_completed_at=completed.isoformat(), fweights=fweights, flags=flg)
            fname = DPL.filename(TEAM, trade_date)
            check = lambda d: DPL.self_check(d, nav=nav, cash=st.cash, held=st.shares, close=close, cfg=CFG, fname=fname, dp_close=dp_close)
            ev = None
            if ev_on:                                     # 事件層 (shadow: 不改 fo; enabled: fo = AI 方案, 或回退的「F4 + 生效中限制」)
                ev = _event_overlay(events=events, layers=layers, phase=phase, research_dir=research_dir, replay_dir=replay_dir, snap=snap, st=st, fo=fo,
                                    nav=nav, close=close, asof_s=asof_s, trade_date=trade_date, first_day=first_day, offline=offline, rdir=rdir,
                                    active=active, deltas=deltas, rnotes=rnotes, builder=build_doc, checker=check,
                                    as_check=lambda f: active_share(f, st, close, nav, trade_date))
                es = ev["summary"]
                res["event_overlay"] = {k: es[k] for k in ("mode", "layers", "status", "ai_variant", "submittable_variant", "notes", "accepted", "active", "research_dir")}
                res["event_overlay"]["n_rejected"] = len(es.get("rejected", []))
                res["event_overlay"]["research_failed"] = not (es.get("research_meta") or {}).get("ok")   # 重跑時不沿用這次 (10/24 稽核 D1)
                if ev["mode"] == "enabled":
                    json.dump(dict(orders=fo.orders, sha256=fo.sha256), open(os.path.join(rdir, "frozen_orders_F4_baseline.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                    fo = ev["fo_main"]
                    if ev["blocked"]: status = "BLOCKED_EVENTS"; notes.append("事件層 enabled: AI 方案、F4 + 生效中限制、純 F4 都未通過檢查 (程式錯誤, 不得上傳)")
                    elif es["status"] == "DEGRADED": status = "DEGRADED" if status == "OK" else status; notes += [f"事件層: {n}" for n in es["notes"]]
            json.dump(dict(asof=fo.asof, trade_date=fo.trade_date, orders=fo.orders, sha256=fo.sha256, evidence={k: (float(v) if isinstance(v, (int, float, np.floating, np.integer)) else v) for k, v in fo.evidence.items()}),
                      open(os.path.join(rdir, "frozen_orders.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
            asr = active_share(fo, st, close, nav, trade_date)
            res["etf_snapshot"] = asr["snapshot"]; notes += asr["notes"]
            if asr["mins"] is not None: res["active_share_min"] = asr["mins"]; res["as_benchmarks_used"] = asr["n_bench"]
            if asr["level"] == "BLOCKED": status = "BLOCKED_AS"
            elif asr["level"] == "UNCHECKED": status = "DEGRADED" if status == "OK" else status
            doc = build_doc(fo)
            if ev and ev["enrich"]:                       # enabled: 事件限制寫入 D-Plan (來源→觀察→推論→決策); 委託不變
                doc = ev["enrich"](doc)
            if llm:                                       # Claude 改寫文字欄位 (數字不動); 自檢不過 → 退回模板
                from . import llm as LLM
                sd = strategy_declared() or {}
                doc2, rep = LLM.narrate(doc, theme=sd.get("theme"), philosophy=sd.get("philosophy"))
                doc2["agent_metadata"]["run_completed_at"] = dt.datetime.now(F.TZ).replace(microsecond=0).isoformat()
                chk2 = check(doc2)
                strip = lambda xs, f: [{k: v for k, v in x.items() if k not in f} for x in xs]
                numbers_locked = (doc2["orders"] == doc["orders"] and doc2["sources"] == doc["sources"]
                                  and strip(doc2["decisions"], {"risk_check"}) == strip(doc["decisions"], {"risk_check"})
                                  and strip(doc2["observations"], {"statement"}) == strip(doc["observations"], {"statement"})
                                  and strip(doc2["inferences"], {"logic", "conclusion", "counter_evidence"}) == strip(doc["inferences"], {"logic", "conclusion", "counter_evidence"})
                                  and doc2["market_view"]["posture"] == doc["market_view"]["posture"])
                rep["numbers_locked"] = numbers_locked
                if rep.get("accepted") and numbers_locked and all(b for _, b, _ in chk2):
                    json.dump(doc, open(os.path.join(rdir, "template_" + fname), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                    doc = doc2; rep["used"] = True
                else:
                    rep["used"] = False; notes.append("LLM 文字未採用 (退回模板): " + str(rep.get("error") or rep.get("rejected"))[:200])
                res["llm"] = rep
            chk = check(doc)
            res["self_check"] = [dict(check=a, ok=bool(b), detail=c) for a, b, c in chk]
            if not all(b for _, b, _ in chk): status = "BLOCKED_SELFCHECK"
            target = fname if status in ("OK", "DEGRADED") else fname.replace(".json", ".NOT_SUBMITTABLE.json")
            json.dump(doc, open(os.path.join(rdir, target), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            res.update(dplan_file=target, n_orders=len(fo.orders), est_cash_ratio=fo.evidence["est_cash_ratio"], posture=fo.evidence["posture"],
                       budget_scale=fo.evidence["budget_scale"], fallback=fo.evidence.get("fallback", ""), orders_sha256=fo.sha256)
        res["status"] = status; res["notes"] = notes
        res["inputs"] = dict(datapack_sha256=dp_sha, feeds=[{k: m[k] for k in ("source", "key", "sha256", "fetched_at", "url")} for m in inp["provs"] + fprov],
                             live_days=inp["live_days"], config=str(CFG))
        json.dump(res, open(os.path.join(rdir, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        _registry(out_root, res)
        return res


def _write_blocked(out_root, trade_date, status, why):
    d = os.path.join(out_root, trade_date, "blocked"); os.makedirs(d, exist_ok=True)
    res = dict(trade_date=trade_date, status=status, notes=[why], at=dt.datetime.now(F.TZ).isoformat())
    json.dump(res, open(os.path.join(d, f"{int(time.time())}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    _registry(out_root, res)
    return res


def _registry(out_root, res):
    p = os.path.join(out_root, "registry.jsonl"); os.makedirs(out_root, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps({k: res.get(k) for k in ("trade_date", "decision_id", "status", "orders_sha256", "run_dir")} | {"logged_at": dt.datetime.now(F.TZ).isoformat()}, ensure_ascii=False) + "\n")
