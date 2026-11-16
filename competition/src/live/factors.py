"""
F4 部署因子 (DY, F_HOLD, REV_YOY_Z, CNTD60) 的「賽中版」計算與評分 (Phase 6)。
歷史銜接: TEJ 面板 (≤ TEJ_END, 已做 PIT 檢查) + 官方日資料 (> TEJ_END)。定義與研究程式一致:
  DY        = 殖利率 (%)            ← TEJ 現金股利率 / 賽中 TWSE BWIBBU_d、TPEx peQryDate
  F_HOLD    = 外資持股比率 (%)       ← TEJ 外資總投資股率 / 賽中 TWSE MI_QFIIS、TPEx insti/qfii
  REV_YOY_Z = (本月年增率 − 前 12 月年增率平均) / 標準差 (min 6 月); 發布後才可用; >75 天無新月份 → 缺
              TEJ 用逐家發布日; 賽中官方 OpenAPI 月營收以 max(次月 11 日, 首次出現在每日快照的日期) 為可用日
  CNTD60    = 60 交易日 (上漲日比例 − 下跌日比例), 以調整報酬判斷 (= 收盤 / 參考價 − 1); 視窗不滿 60 → 缺
評分 (= 研究 score_from): 每因子在可選池內 pct rank → z=(r−0.5)/0.2887 × 方向; 權重凍結 (fold 2025–26 的訓練期 |IC5|);
  加權平均, 權重覆蓋 < 0.5 → 缺
"""
from __future__ import annotations
import glob, os, json, numpy as np, pandas as pd
from . import feeds as F

RV = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEJ_END = pd.Timestamp("2026-10-14")
FACTORS = ["DY", "F_HOLD", "REV_YOY_Z", "CNTD60"]
SIGN = {"DY": 1, "F_HOLD": 1, "REV_YOY_Z": 1, "CNTD60": 1}


def frozen_weights():
    M = pd.read_csv(os.path.join(RV, "outputs", "p3", "fold_manifest.csv"))
    r = M[M.fold == "2025-26_viewed"].iloc[0]
    w = dict(x.split(":") for x in r.weights.split(";"))
    w = {k: float(v) for k, v in w.items()}
    assert set(w) == set(FACTORS), w
    return w


def score_from_factors(fac: dict, eligible: pd.DataFrame, weights: dict):
    """fac: {name: DataFrame(dates × codes)} → 分數 DataFrame (研究 score_from 的同義實作)"""
    ws = np.array([weights[n] for n in FACTORS], float); ws = ws / ws.sum()
    acc = cnt = None
    for n, wi in zip(FACTORS, ws):
        r = fac[n].where(eligible).rank(axis=1, pct=True)
        z = (r - 0.5) / 0.2887 * SIGN[n]
        a = z.fillna(0) * wi; c = z.notna() * wi
        acc = a if acc is None else acc + a; cnt = c if cnt is None else cnt + c
    S = (acc / cnt.where(cnt > 0)).where(cnt >= 0.5)
    return S.where(eligible)


# ------------------------------------------------------------------ 官方日資料 → 寬表
def live_day(d, offline=False):
    """單一交易日的官方資料 → DataFrame(code × 欄位); 任一來源缺 → 對應欄位 NaN 並記錄"""
    out, prov, miss = {}, [], []
    def take(src):
        try:
            D, m = F.get(src, d, offline=offline); prov.append(m); return D
        except (F.FeedMissing, F.FeedError) as e:
            miss.append(f"{src}:{type(e).__name__}"); return None
    tq, oq = take("twse_quotes"), take("tpex_quotes")
    tb, ob = take("twse_bwibbu"), take("tpex_pe")
    tf, of = take("twse_qfiis"), take("tpex_qfii")
    te, oe = take("twse_exright"), take("tpex_exright")
    q = pd.concat([x for x in (tq, oq) if x is not None]) if (tq is not None or oq is not None) else pd.DataFrame()
    q = q[~q.index.duplicated()]
    df = pd.DataFrame(index=q.index)
    for c in ("close", "vwap", "volume", "value", "next_ref", "next_up", "next_dn"):
        df[c] = q[c] if c in q else np.nan
    v = pd.concat([x for x in (tb, ob) if x is not None]) if (tb is not None or ob is not None) else pd.DataFrame(columns=["dy"])
    df["dy"] = v["dy"].reindex(df.index) if len(v) else np.nan
    h = pd.concat([x for x in (tf, of) if x is not None]) if (tf is not None or of is not None) else pd.DataFrame(columns=["f_hold", "issued"])
    h = h[~h.index.duplicated()]
    df["f_hold"] = h["f_hold"].reindex(df.index); df["issued"] = h["issued"].reindex(df.index)
    if oq is not None and "issued" in oq:
        df["issued"] = df["issued"].fillna(oq["issued"].reindex(df.index))
    df["mcap_m"] = df.close * df.issued / 1e6
    ex = pd.concat([x for x in (te, oe) if x is not None]) if (te is not None or oe is not None) else pd.DataFrame(columns=["ex_date", "code", "cash", "stock_ratio"])
    return df, ex, prov, miss


def twse_next_limits(close, ex_events, next_day):
    """上市股 d+1 參考價與漲跌停 (TWSE 無直接欄位): 參考價 = (收盤 − 現金股利) / (1 + 配股率), 若 d+1 為除權息日; 否則 = 收盤"""
    from ..engine.market import limit_prices_from_ref
    ref = close.copy()
    if len(ex_events):
        e = ex_events[ex_events.ex_date == pd.Timestamp(next_day)].drop_duplicates("code").set_index("code")
        for c in e.index.intersection(ref.index):
            cash = e.at[c, "cash"] if np.isfinite(e.at[c, "cash"]) else 0.0
            sr = e.at[c, "stock_ratio"] if np.isfinite(e.at[c, "stock_ratio"]) else 0.0
            ref[c] = (close[c] - cash) / (1 + sr)
    up, dn = limit_prices_from_ref(ref.to_numpy())
    return ref, pd.Series(up, index=ref.index), pd.Series(dn, index=ref.index)


def load_tej_revenue_yoy():
    """TEJ 月營收 (唯讀) → code, ym, rel(發布日), yoy"""
    import openpyxl
    src = os.path.join(RV, "..", "..", "tej_export")
    dfs = []
    for f in sorted(glob.glob(os.path.join(src, "revenue_*.xlsx")) + glob.glob(os.path.join(src, "x_revenue_*.xlsx"))):
        it = openpyxl.load_workbook(f, read_only=True).worksheets[0].iter_rows(values_only=True)
        hdr = next(it); dfs.append(pd.DataFrame(list(it), columns=hdr))
    d = pd.concat(dfs, ignore_index=True)
    out = pd.DataFrame({"code": d["代號"].astype(str).str.strip(), "ym": pd.to_datetime(d["年月"].astype(str) + "/01"),
                        "rel": pd.to_datetime(d["營收發布日"].replace("", np.nan), errors="coerce"),
                        "yoy": pd.to_numeric(d["單月營收成長率％"].replace("", np.nan), errors="coerce")})
    return out.drop_duplicates(["code", "ym"]).dropna(subset=["rel"])


def official_revenue(days, offline=False):
    """官方 OpenAPI 月營收的每日快照 (key = 抓取日) → (DataFrame code, ym, rel, yoy, src; 來源 meta 清單)。
    可用日 rel = max(次月 11 日 (保守, 法定期限 10 日), 該 (代號, 月份) 第一次出現在快照的日期); 沒抓到的日子就是沒看到, 不回填。"""
    rows, prov = [], []
    for d in days:
        d = str(pd.Timestamp(d).date())
        for src in ("twse_rev", "tpex_rev"):
            try:
                D, m = F.get(src, d, offline=offline)
            except (F.FeedMissing, F.FeedError):
                continue
            prov.append(m)
            rows += [dict(code=c, ym=r.ym, seen=pd.Timestamp(d), yoy=r.yoy, src=src) for c, r in D.iterrows()]
    if not rows: return pd.DataFrame(columns=["code", "ym", "rel", "yoy", "src"]), prov
    R = pd.DataFrame(rows).sort_values("seen").drop_duplicates(["code", "ym"], keep="first")
    R["rel"] = pd.concat([R.ym + pd.offsets.MonthBegin(1) + pd.Timedelta(days=10), R.seen], axis=1).max(axis=1)
    return R[["code", "ym", "rel", "yoy", "src"]].reset_index(drop=True), prov


def rev_yoy_z_asof(rev: pd.DataFrame, dates, codes):
    """月營收 (code, ym, rel, yoy) → 交易日 × 代號 的 REV_YOY_Z (與 02c 同義: 只用推進最新月份的發布, >75 天 → 缺)"""
    r = rev.sort_values(["code", "ym"]).copy()
    g = r.groupby("code")["yoy"]
    m12 = g.transform(lambda s: s.shift(1).rolling(12, min_periods=6).mean())
    s12 = g.transform(lambda s: s.shift(1).rolling(12, min_periods=6).std())
    r["z"] = (r.yoy - m12) / (s12 + 1e-9)
    r = r.sort_values(["code", "rel", "ym"]); r["ymx"] = r.groupby("code").ym.cummax()
    r = r[r.ym == r.ymx].drop_duplicates(["code", "rel"], keep="last")
    days = pd.DataFrame({"date": pd.DatetimeIndex(dates)})
    out = pd.DataFrame(np.nan, index=pd.DatetimeIndex(dates), columns=codes)
    for c, x in r.groupby("code"):
        if c not in out.columns: continue
        m = pd.merge_asof(days, x.sort_values("rel"), left_on="date", right_on="rel", direction="backward")
        z = m.z.to_numpy(); age = (m.date - m.rel).dt.days.to_numpy()
        out[c] = np.where(age > 75, np.nan, z)
    return out
