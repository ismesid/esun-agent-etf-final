r"""04 步驟 5：依 README「判斷標準修訂」「第二次審查補充」「執行順序與停止規則」分析（規格在跑測試集前已寫死）。

  python step5_analyze.py test     # 測試集（只在 11/19 03:00 停跑後執行）
  python step5_analyze.py dev      # 開發集 40 筆：只用來除錯程式，不報結論

輸出：outputs/step5_{set}_units.csv、outputs/step5_{set}_summary.json
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P01 = HERE.parent / "01_performance"
sys.path.insert(0, str(P01))
sys.path.insert(0, str(HERE))
import e0_rebuild as E  # noqa: E402
import step4_call as S4  # noqa: E402

DER = ROOT / "data/derived/progress_report_2/04"
OUT = HERE / "outputs"
SEED, B = 20261117, 2000
EST_N = 120
LAST_EVAL = "2026-11-16"
rng = np.random.default_rng(SEED)


# ---------------- 報酬面板（TEJ 到 10/14＋官方行情 10/15 起），市場＝150 檔市值加權（前一日市值）
def panel():
    P = pd.read_pickle(ROOT / "data/tej/panel.pkl")
    md, _ = E.build_market()
    codes = list(md.codes)
    r_tej = P["ret_adj"].reindex(columns=codes)
    w_tej = P["mcap_m"].reindex(columns=codes).shift(1)
    o_tej = P["open"].reindex(columns=codes) / P["close"].reindex(columns=codes).shift(1) - 1  # 開盤相對前收（未調整，敏感度用）
    oc_tej = P["close"].reindex(columns=codes) / P["open"].reindex(columns=codes) - 1
    n = len(md.dates)
    r_live = np.full((n, len(codes)), np.nan)
    for i in range(1, n):
        r_live[i] = (md.close[i] * md.ca_ratio[i] + md.ca_cash[i]) / md.close[i - 1] - 1
    r_live = pd.DataFrame(r_live, index=md.dates, columns=codes)
    w_live = pd.DataFrame(md.mcap, index=md.dates, columns=codes).shift(1)
    # 銜接：live 第一天的前一日市值用 TEJ 最後一天
    w_live.iloc[0] = P["mcap_m"].reindex(columns=codes).iloc[-1].to_numpy()
    first_live = md.dates[0]
    if r_live.iloc[0].isna().all():  # live 第一天的報酬用 TEJ 最後收盤銜接
        tc = P["close"].reindex(columns=codes).iloc[-1].to_numpy()
        r_live.iloc[0] = md.close[0] / tc - 1
    R = pd.concat([r_tej[r_tej.index < first_live], r_live])
    W = pd.concat([w_tej[w_tej.index < first_live], w_live])
    M = (R * W).sum(axis=1) / W.where(R.notna()).sum(axis=1)
    bm = pd.read_csv(P01 / "outputs/benchmarks_daily.csv", index_col=0, parse_dates=True)
    return R, M, bm["ret_e0"].reindex(R.index), codes, (o_tej, oc_tej)


RAWQ = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117/repo_資料探勘/remediation_v1/data_live/raw"


def _num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return np.nan


def open_panel(R, codes, o_tej):
    """每日開盤價（未調整）：TEJ 到 10/14，之後讀證交所／櫃買每日行情原始檔。回傳 DataFrame（日 × 股）"""
    P = pd.read_pickle(ROOT / "data/tej/panel.pkl")
    op = P["open"].reindex(columns=codes)
    rows = {}
    for d in R.index[R.index > op.index.max()]:
        ds = str(d.date()); v = {}
        for src, key, col in (("twse_quotes", "證券代號", "開盤價"), ("tpex_quotes", "代號", "開盤")):
            f = RAWQ / src / f"{ds}.raw"
            if not f.exists():
                continue
            for t in json.loads(f.read_text(encoding="utf-8")).get("tables", []):
                fl = t.get("fields") or []
                if key in fl and col in fl:
                    i, j = fl.index(key), fl.index(col)
                    for r in t["data"]:
                        if r[i] in codes:
                            v[r[i]] = _num(r[j])
        rows[d] = v
    live = pd.DataFrame.from_dict(rows, orient="index").reindex(columns=codes)
    return pd.concat([op[op.index < live.index.min()], live]).reindex(R.index).where(lambda x: x > 0)


def car_open(R, M, OC, MOC, ab, code, T, h, alpha=True):
    """T 日開盤到 T+h−1 收盤的累積異常報酬（08:30 看完事件後能交易到的）；第一天用開盤到收盤"""
    days = R.index; T = pd.Timestamp(T)
    if T not in days or code not in ab:
        return np.nan
    i = days.get_loc(T)
    if i + h - 1 >= len(days) or days[i + h - 1] > pd.Timestamp(LAST_EVAL):
        return np.nan
    r = np.r_[OC[code].iloc[i], R[code].iloc[i + 1:i + h].to_numpy()]
    m = np.r_[MOC.iloc[i], M.iloc[i + 1:i + h].to_numpy()]
    if np.isnan(r).any() or np.isnan(m).any():
        return np.nan
    a, b = ab[code]
    return float(np.prod(1 + r) - 1 - ((h * a) if alpha else 0) - b * (np.prod(1 + m) - 1))


import re  # noqa: E402
YOY = re.compile(r"(?<!\d)\d{1,2}\s*月(?:份)?(?:合併)?(?:營收|營業收入)[^。；\n]{0,60}?年(增|減)(?:率)?(?:高達|達|為|約)?\s*(-?\d+(?:\.\d+)?)\s*[%％]")


def revenue_rule(text):
    """README「簡單規則對照組」：輸入裡最近一則含月營收的事件，第一個年增／年減率 > 0 → 漲、< 0 → 跌；沒有 → 不判斷"""
    for ev in reversed(re.split(r"\n\[\d+\]", text)[1:]):
        if "營收" not in ev:
            continue
        m = YOY.search(ev)
        if m:
            v = float(m[2]) * (-1 if m[1] == "減" else 1)  # 只認「X 月營收…年增／年減 N%」句型（不吃財報、累計數字）
            return 1 if v > 0 else -1 if v < 0 else 0
    return 0


def market_model(R, M, end, codes):
    """end（含）之前最後 120 個交易日，個股對市場 OLS → {code: (a, b)}"""
    idx = R.index[R.index <= pd.Timestamp(end)][-EST_N:]
    ab = {}
    for c in codes:
        y, x = R.loc[idx, c], M.loc[idx]
        ok = y.notna() & x.notna()
        if ok.sum() >= 60:
            b, a = np.polyfit(x[ok], y[ok], 1)
            ab[c] = (a, b)
    return ab, (str(idx[0].date()), str(idx[-1].date()))


def car(R, M, ab, code, T, h, alpha=True):
    """T−1 收盤到 T+h−1 收盤的累積異常報酬；超過 11/16 或資料不足 → NaN"""
    days = R.index
    T = pd.Timestamp(T)
    if T not in days or code not in ab:
        return np.nan
    i = days.get_loc(T)
    if i + h - 1 >= len(days) or days[i + h - 1] > pd.Timestamp(LAST_EVAL):
        return np.nan
    r = R[code].iloc[i:i + h]; m = M.iloc[i:i + h]
    if r.isna().any() or m.isna().any():
        return np.nan
    a, b = ab[code]
    return float(np.prod(1 + r) - 1 - ((h * a) if alpha else 0) - b * (np.prod(1 + m) - 1))


# ---------------- 載入預測
def load_calls(tag, group):
    rows = []
    for f in (DER / "calls" / tag / group).glob("*.json"):
        j = json.loads(f.read_text(encoding="utf-8"))
        o = j.get("output") or {}
        rows.append(dict(T=str(j["T"]), code=str(j["code"]), valid=not j.get("invalid") and bool(o),
                         category=o.get("category"), direction=o.get("direction"), confidence=o.get("confidence")))
    return pd.DataFrame(rows, columns=["T", "code", "valid", "category", "direction", "confidence"])


def prefix(order, done):
    """固定順序的連續前段：第一筆沒跑完之前的所有筆（README 停止規則第 6 點）"""
    keys = set(zip(done["T"], done["code"]))
    n = 0
    for t, c in zip(order["T"], order["code"]):
        if (t, c) not in keys:
            break
        n += 1
    return order.iloc[:n]


# ---------------- 統計
DIR = {"up": 1, "down": -1, "none": 0}


def spread(y, d, w=None):
    w = np.ones(len(y)) if w is None else w
    up, dn = d == 1, d == -1
    if w[up].sum() == 0 or w[dn].sum() == 0:
        return np.nan
    return np.average(y[up], weights=w[up]) - np.average(y[dn], weights=w[dn])


def twoway_ci(df, fn):
    """股票 × 交易日雙向群集重抽樣（pigeonhole）；沒有說漲或說跌的抽樣丟掉補抽"""
    s_ids, s_idx = np.unique(df.code, return_inverse=True)
    d_ids, d_idx = np.unique(df["T"], return_inverse=True)
    out, dropped, tries = [], 0, 0
    while len(out) < B and tries < B * 5:
        tries += 1
        cs = np.bincount(rng.integers(0, len(s_ids), len(s_ids)), minlength=len(s_ids))
        cd = np.bincount(rng.integers(0, len(d_ids), len(d_ids)), minlength=len(d_ids))
        w = (cs[s_idx] * cd[d_idx]).astype(float)
        v = fn(df, w)
        if np.isnan(v):
            dropped += 1; continue
        out.append(v)
    if not out:  # 說漲或說跌其中一邊為 0：無法估計
        return [np.nan, np.nan], 1.0
    return [float(np.quantile(out, .05)), float(np.quantile(out, .95))], dropped / max(tries, 1)


def block_ci(df, fn, L=3):
    days = np.array(sorted(df["T"].unique()))
    out = []
    while len(out) < B:
        starts = rng.integers(0, len(days), int(np.ceil(len(days) / L)))
        pick = np.concatenate([days[(s + np.arange(L)) % len(days)] for s in starts])
        cnt = pd.Series(pick).value_counts()
        w = df["T"].map(cnt).fillna(0).to_numpy(float)
        v = fn(df, w)
        if not np.isnan(v):
            out.append(v)
    return [float(np.quantile(out, .05)), float(np.quantile(out, .95))]


def day_perm_p(df, obs):
    """同日打亂：每個交易日內重排方向（保留當天漲／跌／無影響筆數）；p = (k+1)/(N+1)"""
    y = df.y.to_numpy(); groups = [np.where(df["T"].to_numpy() == t)[0] for t in df["T"].unique()]
    d0 = df.d.to_numpy(); k = 0; hits = []
    for _ in range(B):
        d = d0.copy()
        for g in groups:
            d[g] = rng.permutation(d0[g])
        v = spread(y, d)
        k += (not np.isnan(v)) and v >= obs
        dm = d != 0
        hits.append(float((np.sign(y[dm]) == d[dm]).mean()) if dm.any() else np.nan)
    return (k + 1) / (B + 1), float(np.nanmean(hits))


def crit_41(df):
    """標準 4-1（修訂）：多空價差＋同日打亂；df 欄位 T, code, d, y（每日平均異常報酬）, conf"""
    df = df.dropna(subset=["y"]).reset_index(drop=True)
    y, d = df.y.to_numpy(), df.d.to_numpy()
    n_up, n_dn = int((d == 1).sum()), int((d == -1).sum())
    obs = spread(y, d)
    ci, drop = twoway_ci(df, lambda x, w: spread(x.y.to_numpy(), x.d.to_numpy(), w))
    p, perm_hit = day_perm_p(df, obs) if not np.isnan(obs) else (np.nan, np.nan)
    dm = d != 0
    hit = float((np.sign(y[dm]) == d[dm]).mean()) if dm.any() else None
    base_major = float(max((y[dm] > 0).mean(), (y[dm] < 0).mean())) if dm.any() else None
    enough = n_up >= 30 and n_dn >= 30
    return dict(n=len(df), n_up=n_up, n_down=n_dn, n_none=int((d == 0).sum()), coverage=float(dm.mean()),
                spread=float(obs), ci90_twoway=ci, dropped_draws=drop, perm_p=p,
                hit_rate=hit, baseline_majority=base_major, baseline_shuffle_hit=perm_hit,
                score_mean=float((d * y).mean()),
                spearman_dirconf=float(stats.spearmanr(d * df.conf.fillna(0).to_numpy(), y).statistic),
                verdict=("只描述（說漲或說跌少於 30 筆）" if not enough else
                         "有預測力" if (ci[0] > 0 and p < 0.05) else "沒有證據顯示有預測力"))


def nonoverlap(df):
    keep = []
    for c, g in df.sort_values("T").groupby("code"):
        nxt = None
        for r in g.itertuples():
            if nxt is None or r.T >= nxt:
                keep.append(r.Index); nxt = r.end
    return df.loc[keep]


def main(which):
    U = pd.read_parquet(DER / "units.parquet")
    U["T"] = U["T"].astype(str)
    R, M, Me0, codes, (o_tej, oc_tej) = panel()
    if which == "test":
        tag = "test_sonnet_v1"
        order = pd.read_csv(HERE / "test_order.csv", dtype=str)
        est_end = "2026-10-14"
    else:
        tag = "dev_v1"
        order = U[U.set == "dev"].sample(40, random_state=SEED).sort_values(["T", "code"])[["T", "code"]].astype(str)
        est_end = str(R.index[R.index < pd.Timestamp("2026-09-01")][-1].date())
    ab, win = market_model(R, M, est_end, codes)
    ab_e0 = ab  # E0 敏感度只換評估期市場報酬（估計窗口沒有 E0 歷史）
    days = R.index
    MG = "masked_v2" if (DER / "calls" / tag / "masked_v2").exists() else "masked"  # 11/18 遮名 v2
    calls = {"named": load_calls(tag, "named"), "masked": load_calls(tag, MG)}
    pre = {g: prefix(order, calls[g]) for g in calls}
    summ = dict(set=which, estimation_window=win, masked_version=MG, completed_prefix={g: len(p) for g, p in pre.items()})
    OP = open_panel(R, codes, o_tej)
    CL = pd.read_pickle(ROOT / "data/tej/panel.pkl")["close"].reindex(columns=codes).reindex(R.index)  # 開盤到收盤：TEJ 期用 TEJ 收盤、比賽期用官方收盤
    md, _ = E.build_market()
    live_close = pd.DataFrame(md.close, index=md.dates, columns=codes)
    CL = CL.combine_first(live_close).reindex(R.index)
    OC = CL / OP - 1
    Wd = pd.read_pickle(ROOT / "data/tej/panel.pkl")["mcap_m"].reindex(columns=codes).shift(1).reindex(R.index)
    Wd = Wd.combine_first(pd.DataFrame(md.mcap, index=md.dates, columns=codes).shift(1)).ffill()
    MOC = (OC * Wd).sum(axis=1) / Wd.where(OC.notna()).sum(axis=1)
    summ["open_price_missing_share"] = float(OP.loc[OP.index >= pd.Timestamp(order["T"].min())].isna().mean().mean())

    def frame(g):
        p = pre[g].merge(calls[g], on=["T", "code"], how="left").merge(U[["T", "code", "n_brief"]], on=["T", "code"], how="left")
        p["d"] = p.direction.map(DIR)
        p["conf"] = p.confidence
        p["h"] = p.category.map(S4.HORIZON)
        rows = []
        for r in p.itertuples():
            if not r.valid or pd.isna(r.h):
                rows.append(dict(y=np.nan, y3=np.nan, y_a0=np.nan, y_e0=np.nan, y_open=np.nan, end=None)); continue
            h = int(r.h)
            c = car(R, M, ab, r.code, r.T, h)
            i = days.get_loc(pd.Timestamp(r.T)) if pd.Timestamp(r.T) in days else None
            rows.append(dict(y=c / h, y3=car(R, M, ab, r.code, r.T, 3) / 3, y_a0=car(R, M, ab, r.code, r.T, h, alpha=False) / h,
                             y_e0=(car(R, Me0, ab_e0, r.code, r.T, h) / h) if which == "test" else np.nan,
                             y_open=car_open(R, M, OC, MOC, ab, r.code, r.T, h) / h,
                             end=str(days[min(i + h, len(days) - 1)].date()) if i is not None else None))
        return pd.concat([p.reset_index(drop=True), pd.DataFrame(rows)], axis=1)

    F = {g: frame(g) for g in pre}
    for g, f in F.items():
        f.to_csv(OUT / f"step5_{which}_{g}.csv", index=False, encoding="utf-8-sig")
    n = F["named"]
    nv = n[n.valid == True]  # noqa: E712
    summ["n_invalid_named"] = int((n.valid != True).sum())  # noqa: E712
    summ["truncated_share"] = float((n.n_brief.fillna(0) > 0).mean()) if len(n) else None
    # 主檢定：Sonnet 不遮名 4-1
    summ["main_4_1_named"] = crit_41(nv[["T", "code", "d", "y", "conf"]])
    sens = {}
    sens["alpha0"] = crit_41(nv.assign(y=nv.y_a0)[["T", "code", "d", "y", "conf"]])
    sens["h3_only"] = crit_41(nv[nv.h == 3][["T", "code", "d", "y", "conf"]])
    if which == "test":
        sens["market_e0"] = crit_41(nv.assign(y=nv.y_e0)[["T", "code", "d", "y", "conf"]])
    x = nv.dropna(subset=["y"])
    sens["day_block_ci90"] = block_ci(x, lambda q, w: spread(q.y.to_numpy(), q.d.to_numpy(), w))
    no = nonoverlap(x)
    s_ids = no["T"].unique()
    bs = []
    while len(bs) < B:
        cnt = pd.Series(rng.choice(s_ids, len(s_ids))).value_counts()
        v = spread(no.y.to_numpy(), no.d.to_numpy(), no["T"].map(cnt).fillna(0).to_numpy(float))
        if not np.isnan(v):
            bs.append(v)
    sens["nonoverlap"] = dict(n=len(no), spread=float(spread(no.y.to_numpy(), no.d.to_numpy())),
                              ci90_day=[float(np.quantile(bs, .05)), float(np.quantile(bs, .95))])
    sens["open_based"] = crit_41(nv.assign(y=nv.y_open)[["T", "code", "d", "y", "conf"]])  # T 日開盤起算（README 附錄）
    summ["sensitivity_4_1_named"] = sens
    # 簡單規則對照組（探索性）：同一批筆，最近一則月營收年增率正 → 漲、負 → 跌；期間用「月營收」類別的期間
    rr = n.merge(U[["T", "code", "input_named"]], on=["T", "code"], how="left")
    rr["d_rule"] = rr.input_named.fillna("").map(revenue_rule)
    hr = int(S4.HORIZON["月營收"])
    rr["y_rule"] = [car(R, M, ab, c, t, hr) / hr for c, t in zip(rr.code, rr["T"])]
    rule = crit_41(rr.assign(d=rr.d_rule, y=rr.y_rule, conf=1.0)[["T", "code", "d", "y", "conf"]])
    both = rr[(rr.d_rule != 0) & (rr.valid == True)]  # noqa: E712
    summ["rule_revenue_4_1"] = dict(rule=rule, n_rule_calls=int((rr.d_rule != 0).sum()),
                                    ai_same_units=crit_41(both[["T", "code", "d", "y", "conf"]]) if len(both) else None,
                                    agree_with_ai=float((both.d == both.d_rule).mean()) if len(both) else None)
    # 次要：遮名組 4-1
    m = F["masked"]
    mv = m[m.valid == True]  # noqa: E712
    if len(mv):
        summ["secondary_4_1_masked"] = crit_41(mv[["T", "code", "d", "y", "conf"]])
    # 4-2 配對（共同 3 日期間）
    pair = n.merge(m, on=["T", "code"], suffixes=("_n", "_m"))
    pair = pair[(pair.valid_n == True) & (pair.valid_m == True)].dropna(subset=["y3_n"])  # noqa: E712
    if len(pair):
        pair = pair.assign(diff=pair.d_n * pair.y3_n - pair.d_m * pair.y3_n)
        fn = lambda q, w: float(np.average(q["diff"].to_numpy(), weights=w)) if w.sum() > 0 else np.nan  # noqa: E731
        ci, _ = twoway_ci(pair.rename(columns={"code": "code"}), fn)
        leak = load_calls("leak_v2", "leak") if (DER / "calls/leak_v2").exists() else pd.DataFrame()
        summ["paired_4_2"] = dict(n_pairs=len(pair), mean_diff=float(pair["diff"].mean()), ci90_twoway=ci,
                                  direction_agree=float((pair.d_n == pair.d_m).mean()),
                                  category_agree=float((pair.category_n == pair.category_m).mean()),
                                  verdict="公司名稱有影響" if (ci[0] > 0 or ci[1] < 0) else "沒有證據顯示公司名稱有影響")
    # 洩漏檢查
    for ltag in ("leak_v2", "leak_v3"):
        lf = DER / "calls" / ltag / "leak"
        if lf.exists():
            ind = S4.industries()
            info = {}
            sys.path.insert(0, str(HERE))
            import step3_inputs as S3
            comp = S3.companies()
            rows = []
            for f in lf.glob("*.json"):
                j = json.loads(f.read_text(encoding="utf-8")); o = j.get("output") or {}
                c = str(j["code"]); short = comp.get(c, {}).get("short", "")
                rows.append(dict(code=c, hit=(str(o.get("code", "")).strip() == c) or (short and short in str(o.get("name", ""))),
                                 ind_hit=o.get("industry") == ind.get(c), n_units=int((U.code == c).sum())))
            L = pd.DataFrame(rows)
            summ[ltag] = dict(n=len(L), hit_rate=float(L.hit.mean()), industry_hit=float(L.ind_hit.mean()),
                                industry_baseline_semis=float(np.mean([ind.get(c) == "半導體業" for c in codes])),
                                hit_rate_weighted=float(np.average(L.hit, weights=L.n_units)),
                                masking_failed=bool(L.hit.mean() > 0.20), guessed_codes=L[L.hit].code.tolist())
    json.dump(summ, open(OUT / f"step5_{which}_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dev")
