"""01 比賽表現 — 步驟 4（什麼情況下表現好，標準 1-5）與步驟 5（推測原因）。

共用：
- 個股日報酬 r ＝ (收盤 × 股數調整 ＋ 現金股利) / 前日收盤 − 1（同 e0_rebuild.passive）。
- 權重一律用「前一日收盤後」的權重（期初權重）；我們的股數由官方成交累加，淨值用官方淨值；E0 用 e0_weights_daily.csv。
  第一天 10/27 兩邊期初都是全現金，當天的報酬全部來自「以 VWAP 買進到收盤」，歸入「交易日內差異」。
- 每日超額 ＝ 我們 − E0（官方日報酬 − 重建 E0 日報酬）＝ 持股部分差 ＋ 交易日內差異（成交價與收盤價的差、費用）。
步驟 4：
- 大盤漲／跌日：依 E0 日報酬正負。電子強／弱日：150 檔可選池內電子（產業別 24～31）與非電子的市值加權
  日報酬差（前一日市值加權）正負。每組報天數、平均超額、平均 (β−1)×E0（β＝1.14 主、0.863 敏感度）。
- 標準 1-5：少於 5 天不下結論；不做檢定。漲日超額為正、跌日為負，且大小與 (β−1)×E0 相近 → 歸因「曝險」。
- 11/16 單日拆到個股。
步驟 5：
- 跨日加總：每天的項目乘上 E0 前一日累計淨值 G_b,t−1 再相加；累計超額 ＝ Σ G_b,t−1·(rp−rb) ＋ Σ (G_p,t−1 − G_b,t−1)·rp，
  後者列為「複利項」，各項加總剛好等於累計超額。權重平均只算 10/28 起（兩邊都已建倉）。
- Brinson（BHB）逐日：產業 ＝ 官方產業別代碼（另含「現金」），配置 ＝ (wp−wb)·rb，選股 ＝ wb·(rp−rb)，交互 ＝ (wp−wb)·(rp−rb)；
  E0 沒持有的產業，rb 用 150 檔可選池該產業的市值加權報酬。逐日相加（不做跨期連結），連結差另報。
- 因子：曝險 ＝ 持股權重 × 可選池內 z（10/22 因子值，pct rank → (r−0.5)/0.2887，同比賽評分），相對 E0；
  因子報酬 ＝ 單位曝險的因子模擬組合報酬 Σ z·r / Σ z²（Grinold & Kahn 的 factor portfolio；只用當日橫斷面，不做時間序列迴歸）。
  貢獻 ＝ Σ_日 相對曝險 × 因子報酬。
- 台積電：權重差，主動貢獻 ＝ Σ_日 (wp−wb)·(r_2330 − r_E0)。
需先跑 e0_rebuild.py、step2_vs_e0.py、step3.py。
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "outputs"
PACK = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117"
SNAP = PACK / "extra/platform_fetch_20261117/platform_snapshot.json"
STATIC = PACK / "esun-agent-fund/ai_branch/cache/static"
BETA_MAIN, MIN_DAYS = 1.14, 5
ELEC = {f"{i}" for i in range(24, 32)}
IND_NAME = {"01": "水泥", "02": "食品", "03": "塑膠", "04": "紡織", "05": "電機機械", "06": "電器電纜", "08": "玻璃陶瓷",
            "10": "鋼鐵", "12": "汽車", "15": "航運", "17": "金融保險", "18": "貿易百貨", "20": "其他", "21": "化學",
            "22": "生技醫療", "23": "油電燃氣", "24": "半導體", "25": "電腦及週邊", "26": "光電", "27": "通信網路",
            "28": "電子零組件", "29": "電子通路", "30": "資訊服務", "31": "其他電子", "32": "文化創意", "36": "數位雲端",
            "38": "居家生活", "CASH": "現金"}

sys.path.insert(0, str(HERE))
import e0_rebuild as E  # noqa: E402


def industries(codes):
    t = json.loads((STATIC / "twse_company.json").read_text(encoding="utf-8"))
    o = json.loads((STATIC / "tpex_company.json").read_text(encoding="utf-8"))
    m = {r["公司代號"]: r["產業別"] for r in t}
    for r in o:
        m.setdefault(r["SecuritiesCompanyCode"], r["SecuritiesIndustryCode"])
    s = pd.Series({c: m[c].strip() for c in codes})
    dates = sorted({r["出表日期"] for r in t} | {r["Date"] for r in o})
    return s, dates


def our_weights(md, nav):
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    by = defaultdict(list)
    for t in snap["trades"]["results"]:
        if t["outcome"] == "filled":
            by[t["trade_date"]].append(t)
    sh = pd.Series(0.0, index=md.codes); rows = {}
    for i, d in enumerate(md.dates):
        ds = str(d.date())
        for t in by.get(ds, []):
            sh[t["code"]] += t["shares"] if t["side"] == "buy" else -t["shares"]
        if ds in nav.index:
            rows[ds] = sh * np.nan_to_num(md.close_ff[i]) / nav[ds]
    return pd.DataFrame(rows).T


def main():
    md, _ = E.build_market()
    codes = list(md.codes); days = [str(d.date()) for d in md.dates]
    n = len(days)
    R = pd.DataFrame([(md.close[i] * md.ca_ratio[i] + md.ca_cash[i]) / md.close[i - 1] - 1 for i in range(1, n)],
                     index=days[1:], columns=codes)
    MC = pd.DataFrame(md.mcap, index=days, columns=codes); EL = pd.DataFrame(md.eligible, index=days, columns=codes)
    b = pd.read_csv(OUT / "benchmarks_daily.csv", index_col="date")
    b.index = b.index.astype(str)
    assert list(b.index) == days[1:]
    Wp_end = our_weights(md, b.nav_ours).reindex(columns=codes).fillna(0)
    We_end = pd.read_csv(OUT / "e0_weights_daily.csv", index_col="date").reindex(columns=codes).fillna(0)
    We_end.index = We_end.index.astype(str)
    zero = pd.DataFrame(0.0, index=[days[0]], columns=codes)
    Wp = pd.concat([zero, Wp_end]).iloc[:-1]; Wp.index = days[1:]     # 期初權重
    We = pd.concat([zero, We_end]).iloc[:-1]; We.index = days[1:]
    beta_act = json.loads((OUT / "step3_summary.json").read_text(encoding="utf-8"))["criterion_1_3"]["regression"]["beta"]
    ind, ind_dates = industries(codes)

    # ---------------- 步驟 4 ----------------
    d = pd.DataFrame(index=days[1:])
    d["ret_ours"] = b.ret_ours; d["ret_e0"] = b.ret_e0; d["excess"] = d.ret_ours - d.ret_e0
    d["hold_ours"] = (Wp * R).sum(axis=1); d["hold_e0"] = (We * R).sum(axis=1)
    d["hold_excess"] = d.hold_ours - d.hold_e0; d["intraday_trade"] = d.excess - d.hold_excess
    mprev = MC.shift(1).iloc[1:].where(EL.shift(1).iloc[1:].astype(bool))
    is_e = ind.reindex(codes).isin(ELEC).to_numpy()
    cw = lambda mask: (mprev.loc[:, mask] * R.loc[:, mask]).sum(axis=1) / mprev.loc[:, mask].sum(axis=1)
    d["ret_elec"] = cw(is_e); d["ret_nonelec"] = cw(~is_e); d["elec_minus_non"] = d.ret_elec - d.ret_nonelec
    d["expo_main"] = (BETA_MAIN - 1) * d.ret_e0; d["expo_actual"] = (beta_act - 1) * d.ret_e0
    d["market"] = np.where(d.ret_e0 > 0, "漲日", "跌日"); d["elec"] = np.where(d.elec_minus_non > 0, "電子強", "電子弱")
    d.to_csv(OUT / "step4_daily.csv", encoding="utf-8-sig", index_label="date")

    def grp(col):
        out = {}
        for k, g in d.groupby(col):
            out[k] = dict(days=len(g), enough=len(g) >= MIN_DAYS, mean_excess=g.excess.mean(),
                          mean_hold_excess=g.hold_excess.mean(), mean_e0=g.ret_e0.mean(),
                          mean_expo_beta_1_14=g.expo_main.mean(), mean_expo_beta_actual=g.expo_actual.mean(),
                          dates=list(g.index))
        return out
    G_m, G_e = grp("market"), grp("elec")
    up, dn = G_m.get("漲日"), G_m.get("跌日")
    sign_ok = bool(up and dn and up["mean_excess"] > 0 and dn["mean_excess"] < 0)
    both_enough = bool(up and dn and up["enough"] and dn["enough"])
    v15 = ("組別少於 5 天，不下結論" if not both_enough else
           "符合「漲日正、跌日負」，再看大小是否與 (β−1)×E0 相近" if sign_ok else
           "不符合「漲日超額為正、跌日為負」→ 不能以 β＝1.14 的曝險解釋")
    actual_pattern = bool(up and dn and up["mean_excess"] < 0 and dn["mean_excess"] > 0)

    i16 = days.index("2026-11-16") - 1
    day = "2026-11-16"
    s16 = pd.DataFrame({"name": None, "industry": ind, "w_ours": Wp.loc[day], "w_e0": We.loc[day], "ret": R.loc[day]})
    s16["contrib_ours"] = s16.w_ours * s16.ret; s16["contrib_e0"] = s16.w_e0 * s16.ret
    s16["contrib_diff"] = s16.contrib_ours - s16.contrib_e0
    s16 = s16[(s16.w_ours > 0) | (s16.w_e0 > 0)].drop(columns="name").sort_values("contrib_diff")
    s16.to_csv(OUT / "step4_1116_by_stock.csv", encoding="utf-8-sig", index_label="code")

    # ---------------- 步驟 5：Brinson ----------------
    sect = ind.reindex(codes)
    rows = []
    for t in days[1:]:
        wp, wb, r = Wp.loc[t], We.loc[t], R.loc[t].fillna(0)
        mp = mprev.loc[t]
        for j in sorted(set(sect)) + ["CASH"]:
            if j == "CASH":
                WP, WB, RP, RB = 1 - wp.sum(), 1 - wb.sum(), 0.0, 0.0
            else:
                m = (sect == j).to_numpy()
                WP, WB = wp[m].sum(), wb[m].sum()
                pool_r = (mp[m] * r[m]).sum() / mp[m].sum() if mp[m].sum() > 0 else 0.0
                RB = (wb[m] * r[m]).sum() / WB if WB > 1e-12 else pool_r
                RP = (wp[m] * r[m]).sum() / WP if WP > 1e-12 else RB
            if WP < 1e-12 and WB < 1e-12:
                continue
            rows.append(dict(date=t, industry=j, wp=WP, wb=WB, rp=RP, rb=RB, alloc=(WP - WB) * RB,
                             select=WB * (RP - RB), inter=(WP - WB) * (RP - RB)))
    B = pd.DataFrame(rows)
    gb = (1 + d.ret_e0).cumprod().shift(1).fillna(1.0); gp = (1 + d.ret_ours).cumprod().shift(1).fillna(1.0)
    B["g"] = B.date.map(gb)
    for c in ("alloc", "select", "inter"):
        B[c + "_L"] = B[c] * B.g
    Bw = B[B.date >= days[2]]
    B.to_csv(OUT / "step5_brinson_daily.csv", encoding="utf-8-sig", index=False)
    S = B.groupby("industry").agg(alloc=("alloc_L", "sum"), select=("select_L", "sum"), inter=("inter_L", "sum"))
    S = Bw.groupby("industry").agg(wp_avg=("wp", "mean"), wb_avg=("wb", "mean")).join(S, how="outer").fillna(0)
    S["total"] = S[["alloc", "select", "inter"]].sum(axis=1)
    S["name"] = [IND_NAME.get(k, k) for k in S.index]
    S = S.sort_values("total")
    S.to_csv(OUT / "step5_brinson_by_industry.csv", encoding="utf-8-sig", index_label="industry")
    grp_of = lambda j: ("現金" if j == "CASH" else "半導體" if j == "24" else "其他電子" if j in ELEC
                        else "金融保險" if j == "17" else "傳產與其他")
    C = S.groupby([grp_of(j) for j in S.index])[["wp_avg", "wb_avg", "alloc", "select", "inter", "total"]].sum()
    cum_excess = float((1 + d.ret_ours).prod() - (1 + d.ret_e0).prod())
    hold_L = float((d.hold_excess * gb).sum()); trade_L = float((d.intraday_trade * gb).sum())
    compound = float(((gp - gb) * d.ret_ours).sum())
    brinson = dict(scaling="每日 × G_b,t−1", sum_alloc=float(S.alloc.sum()), sum_select=float(S.select.sum()),
                   sum_inter=float(S.inter.sum()), holding_excess=hold_L, check_brinson_eq_hold=float(S.total.sum()) - hold_L,
                   intraday_trade=trade_L, compounding=compound, cum_excess=cum_excess,
                   check_sum=hold_L + trade_L + compound - cum_excess,
                   unscaled=dict(sum_alloc=float(B.alloc.sum()), sum_select=float(B.select.sum()), sum_inter=float(B.inter.sum()),
                                 sum_daily_excess=float(d.excess.sum())),
                   coarse=C.round(6).to_dict(orient="index"))

    # ---------------- 步驟 5：因子 ----------------
    F = pd.read_csv(OUT / "step3_factors_returns.csv", dtype={"code": str}).set_index("code").reindex(codes)
    el = F.eligible.astype(bool)
    facs = ["DY", "F_HOLD", "REV_YOY_Z", "CNTD60"]
    Z = pd.DataFrame({k: ((F[k].where(el).rank(pct=True) - 0.5) / 0.2887) for k in facs}).fillna(0)
    fr, xp, xb = {}, {}, {}
    for k in facs:
        z = Z[k]; zz = (z ** 2).sum()
        fr[k] = R.fillna(0).mul(z, axis=1).sum(axis=1) / zz          # 單位曝險因子組合的日報酬
        xp[k] = Wp.mul(z, axis=1).sum(axis=1); xb[k] = We.mul(z, axis=1).sum(axis=1)
    FR, XP, XB = pd.DataFrame(fr), pd.DataFrame(xp), pd.DataFrame(xb)
    ACT = XP - XB; CON = (ACT * FR).mul(gb, axis=0)
    pd.concat({"factor_ret": FR, "exp_ours": XP, "exp_e0": XB, "contrib": CON}, axis=1).to_csv(
        OUT / "step5_factor_daily.csv", encoding="utf-8-sig", index_label="date")
    after = days[2:]   # 10/28 起兩邊都已建倉
    factor = {k: dict(exp_ours_avg=float(XP.loc[after, k].mean()), exp_e0_avg=float(XB.loc[after, k].mean()),
                      active_exp_avg=float(ACT.loc[after, k].mean()), factor_ret_cum=float((1 + FR[k]).prod() - 1),
                      factor_ret_sum=float(FR[k].sum()), contrib=float(CON[k].sum())) for k in facs}
    factor_total = float(CON.sum().sum())

    # ---------------- 步驟 5：台積電 ----------------
    tw = pd.DataFrame({"wp": Wp["2330"], "wb": We["2330"], "r": R["2330"], "r_e0": d.ret_e0})
    tw["active"] = (tw.wp - tw.wb) * (tw.r - tw.r_e0) * gb; tw["naive"] = (tw.wp - tw.wb) * tw.r * gb
    tsmc = dict(wp_avg=float(tw.wp.loc[after].mean()), wb_avg=float(tw.wb.loc[after].mean()),
                wp_end=float(Wp_end.loc["2026-11-16", "2330"]), wb_end=float(We_end.loc["2026-11-16", "2330"]),
                ret_cum=float((1 + tw.r).prod() - 1), active_contrib=float(tw.active.sum()), naive_contrib=float(tw.naive.sum()))

    # 每檔相對 E0 的主動貢獻 Σ (wp−wb)·(r_i − r_E0)·G_b,t−1
    act = (Wp - We).mul(1, axis=0) * R.fillna(0).sub(d.ret_e0, axis=0)
    PS = pd.DataFrame({"industry": ind, "wp_avg": Wp.loc[after].mean(), "wb_avg": We.loc[after].mean(),
                       "ret_cum": (1 + R.fillna(0)).prod() - 1, "active_contrib": act.mul(gb, axis=0).sum()})
    PS = PS[(PS.wp_avg > 0) | (PS.wb_avg > 0)].sort_values("active_contrib")
    PS.to_csv(OUT / "step5_active_by_stock.csv", encoding="utf-8-sig", index_label="code")
    G = lambda g: {k: {kk: (round(vv, 6) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in g.items()}
    out = dict(
        beta_actual=beta_act, industry_source=dict(files=["twse_company.json", "tpex_company.json"], 出表日期=ind_dates),
        step4=dict(by_market=G(G_m), by_elec=G(G_e), criterion_1_5=dict(both_groups_ge_5=both_enough,
                   up_pos_down_neg=sign_ok, verdict=v15, reversed_pattern_up_neg_down_pos=actual_pattern),
                   day_1116=dict(ret_ours=float(d.loc[day, "ret_ours"]), ret_e0=float(d.loc[day, "ret_e0"]),
                                 hold_ours=float(d.loc[day, "hold_ours"]), hold_e0=float(d.loc[day, "hold_e0"]),
                                 top_drag=s16.head(5)[["w_ours", "w_e0", "ret", "contrib_diff"]].round(5).to_dict(orient="index"),
                                 top_help=s16.tail(5)[["w_ours", "w_e0", "ret", "contrib_diff"]].round(5).to_dict(orient="index"))),
        step5=dict(brinson=brinson, factor=factor, factor_total=factor_total,
                   holding_excess_unexplained_by_factors=hold_L - factor_total, tsmc=tsmc,
                   active_by_stock_sum=float(PS.active_contrib.sum())))
    (OUT / "step45_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2, default=float), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2, default=float))
    print(S.round(5).to_string())


if __name__ == "__main__":
    main()
