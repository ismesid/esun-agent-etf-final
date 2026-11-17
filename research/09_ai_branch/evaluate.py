r"""
評分（交接文件 §2，看結果前寫死）→ reports\verdict.md、reports\metrics.json
  M1 選股辨別力：每日 AI 分數 vs 5 日報酬（下一交易日均價 → 再 5 日均價）的橫斷面排名相關；
     增量 IC：rank(AI) 對 [rank(四因子分數), rank(20 日報酬)] 回歸取殘差，殘差與 5 日報酬的排名相關。
     平均與 Newey–West t（lag 4）；對照：四因子 IC、20 日動能 IC、安慰劑（同日打亂 AI 分數 1,000 次）。
  M2 避開壞股：避開名單 5 日報酬 − 150 檔等權平均；安慰劑：同日隨機抽同樣檔數 1,000 次，單尾 p。
  M3 抓風口：題材成分股等權報酬 − 150 檔等權，期限 = AI 自訂（≤ 20 日）；同方向、成分相似（Jaccard ≥ 0.5）的題材在期限內只算第一次；
     命中 = 超額報酬方向與 AI 相同；對照 = 同成分股「延續過去 20 日相對方向」；McNemar 精確單尾 p。
  M4 大盤風險：各風險等級隔日加權指數報酬分布（只描述）。
  M5 推理可信度：引用通過率、工具／防偷看違規、修正後組合合規（模擬無無效日、無警告）。
通過 = (1) 回測期 M1 增量 IC 平均 > 0 且 NW t ≥ 2.0，比賽期平均同號；(2) 回測期 M2 或 M3 單尾 p < 0.05；
       (3) 引用通過率 ≥ 95%、防偷看違規 0、修正後組合合規。投資組合績效照列，不是通過條件。
"""
from __future__ import annotations
import argparse, datetime as dt, json, math, os
import numpy as np, pandas as pd
from scipy import stats as SS
import common as C
import market as M
import simulate as S

N_PLACEBO, SEED = 1000, 20261108
THRESH = dict(nw_t=2.0, p=0.05, quote_rate=0.95)


def load_fixed(tag: str, asofs: list[str]) -> dict:
    out = {}
    for a in asofs:
        fx = C.jload(os.path.join(C.RUNS, tag, a, "fixed.json"))
        if fx:
            out[a] = fx
    return out


def nw_t(x, lag=4):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; T = len(x)
    if T < 3:
        return float("nan"), T
    e = x - x.mean()
    s = (e @ e) / T
    for k in range(1, min(lag, T - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / T
    return float(x.mean() / math.sqrt(s / T)) if s > 0 else float("nan"), T


def _rank(s: pd.Series) -> pd.Series:
    return s.rank(method="average")


def _resid(y: np.ndarray, X: np.ndarray) -> np.ndarray:
    X1 = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(X1, y, rcond=None)
    return y - X1 @ b


def _spear(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(SS.spearmanr(a, b).statistic)


def m1_day(fx: dict, asof: str, rng) -> dict | None:
    f = M.fwd_ret(asof, 5)
    if f is None:
        return None
    mt = M.market_table(asof)
    inp = M.day_inputs(asof)
    codes = [c for c in C.codes150() if np.isfinite(f.get(c, np.nan))]
    ai = pd.Series(fx["scores"]).reindex(codes).astype(float)
    f4 = inp["score"].reindex(codes).astype(float)
    r20 = mt["r20"].reindex(codes).astype(float)
    y = f.reindex(codes).to_numpy(float)
    f4r = _rank(f4.fillna(f4.mean())).to_numpy(); r20r = _rank(r20.fillna(r20.mean())).to_numpy()
    X = np.column_stack([f4r, r20r])
    air = _rank(ai).to_numpy()
    res = _resid(air, X)
    ic, inc = _spear(ai, y), _spear(res, y)
    # 安慰劑：同日打亂 AI 分數
    pl_ic, pl_inc = np.empty(N_PLACEBO), np.empty(N_PLACEBO)
    for k in range(N_PLACEBO):
        p = rng.permutation(air)
        pl_ic[k] = _spear(p, y); pl_inc[k] = _spear(_resid(p, X), y)
    return dict(asof=asof, n=len(codes), ic=ic, inc_ic=inc, f4_ic=_spear(f4.fillna(f4.mean()), y), mom_ic=_spear(r20.fillna(r20.mean()), y),
                n_nonzero=int((ai != 0).sum()), pl_ic=pl_ic, pl_inc=pl_inc)


def m1(fxs: dict, rng) -> tuple[pd.DataFrame, dict]:
    rows = [r for r in (m1_day(fx, a, rng) for a, fx in fxs.items()) if r]
    if not rows:
        return pd.DataFrame(), {}
    df = pd.DataFrame([{k: v for k, v in r.items() if not k.startswith("pl_")} for r in rows]).set_index("asof")
    PI = np.nanmean(np.vstack([r["pl_ic"] for r in rows]), axis=0); PN = np.nanmean(np.vstack([r["pl_inc"] for r in rows]), axis=0)
    out = {}
    for k in ("ic", "inc_ic", "f4_ic", "mom_ic"):
        t, T = nw_t(df[k]); out[k] = dict(mean=float(df[k].mean()), nw_t=t, days=T)
    out["placebo_p_ic"] = float((PI >= df.ic.mean()).mean())
    out["placebo_p_inc"] = float((PN >= df.inc_ic.mean()).mean())
    out["placebo_inc_95"] = float(np.percentile(PN, 95))
    out["ic_ci95"] = S.block_bootstrap_mean(df.inc_ic.to_numpy())
    return df, out


def m2(fxs: dict, rng) -> dict:
    obs, pls, days = [], [], 0
    for a, fx in fxs.items():
        f = M.fwd_ret(a, 5)
        if f is None or not fx["avoid"]:
            continue
        f = f.dropna(); av = [c for c in fx["avoid"] if c in f.index]
        if not av:
            continue
        days += 1
        base = f.mean()
        obs.append(f[av].mean() - base)
        v = f.to_numpy()
        pls.append(np.array([v[rng.choice(len(v), len(av), replace=False)].mean() - base for _ in range(N_PLACEBO)]))
    if not obs:
        return dict(days=0)
    o = float(np.mean(obs)); P = np.mean(np.vstack(pls), axis=0)
    return dict(days=days, n_picks=sum(len(fx["avoid"]) for fx in fxs.values()), excess_mean=o, placebo_p=float((P <= o).mean()),
                placebo_mean=float(P.mean()), hit_rate=float(np.mean(np.array(obs) < 0)))


def _theme_ret(codes, d1, h, av):
    try:
        d2 = C.td_shift(d1, h)
    except (IndexError, KeyError):
        return None
    t1, t2 = pd.Timestamp(d1), pd.Timestamp(d2)
    if t2 not in av.index or t1 not in av.index:
        return None
    r = av.loc[t2] / av.loc[t1] - 1
    return float(r.reindex(codes).mean() - r.mean())


def m3(fxs: dict) -> tuple[pd.DataFrame, dict]:
    av = M.price_panel()["adj_vwap"]
    active, rows = [], []
    for a in sorted(fxs):
        fx = fxs[a]; d1 = C.next_td(a)
        active = [x for x in active if x["until"] >= a]
        mt = M.market_table(a)
        for t in fx["themes"]:
            s = set(t["codes"])
            dup = any(x["dir"] == t["direction"] and len(s & x["codes"]) / len(s | x["codes"]) >= 0.5 for x in active)
            if dup:
                continue
            h = t["horizon_days"]
            try:
                until = C.td_shift(a, h)
            except (IndexError, KeyError):
                until = "9999-12-31"
            active.append(dict(dir=t["direction"], codes=s, until=until))
            ex = _theme_ret(t["codes"], d1, h, av)
            mom = float(mt["r20"].reindex(t["codes"]).mean() - mt["r20"].mean())
            sgn = 1 if t["direction"] == "看多" else -1
            rows.append(dict(asof=a, name=t["name"], direction=t["direction"], n=len(s), h=h, excess=ex,
                             ai_hit=None if ex is None else bool(np.sign(ex) == sgn),
                             mom_hit=None if ex is None else bool(np.sign(ex) == np.sign(mom))))
    df = pd.DataFrame(rows)
    if df.empty:
        return df, dict(themes=0)
    done = df[df.excess.notna()]
    b = int((done.ai_hit & ~done.mom_hit).sum()); c = int((~done.ai_hit & done.mom_hit).sum())
    p = float(SS.binomtest(b, b + c, 0.5, alternative="greater").pvalue) if b + c else float("nan")
    return df, dict(themes=len(df), scored=len(done), pending=int(df.excess.isna().sum()), ai_hit_rate=float(done.ai_hit.mean()) if len(done) else float("nan"),
                    mom_hit_rate=float(done.mom_hit.mean()) if len(done) else float("nan"), mcnemar_b=b, mcnemar_c=c, mcnemar_p=p,
                    binom_p_vs_half=float(SS.binomtest(int(done.ai_hit.sum()), len(done), 0.5, alternative="greater").pvalue) if len(done) else float("nan"))


def m4(fxs: dict) -> dict:
    import market_public as MP
    tx = MP.taiex("2026-07-01", M.last_price_day()).close
    out = {}
    for a, fx in fxs.items():
        d1 = C.next_td(a)
        if pd.Timestamp(d1) in tx.index and pd.Timestamp(a) in tx.index:
            out.setdefault(fx["market_risk"], []).append(tx[pd.Timestamp(d1)] / tx[pd.Timestamp(a)] - 1)
    return {k: dict(days=len(v), mean=float(np.mean(v)), std=float(np.std(v)), mean_abs=float(np.mean(np.abs(v)))) for k, v in out.items()}


def m5(tag: str, fxs: dict, sims: list[pd.DataFrame]) -> dict:
    q = sum(fx["stats"]["quotes"] for fx in fxs.values()); qok = sum(fx["stats"]["quotes_ok"] for fx in fxs.values())
    tool = sum(len(fx.get("tool_problems") or []) for fx in fxs.values())
    void = {k: sum(fx["stats"][k] for fx in fxs.values()) for k in ("void_strong", "void_avoid", "void_theme")}
    fixes = sum(len(fx["fixes"]) for fx in fxs.values())
    inval = sum(int((~d.valid.astype(bool)).sum()) for d in sims); warns = max([int(d.warns.max()) for d in sims] or [0])
    return dict(days=len(fxs), quotes=q, quotes_ok=qok, quote_rate=qok / q if q else float("nan"), tool_violations=tool, fixes=fixes,
                **void, sim_invalid_days=inval, sim_warns=warns)


def perf(tag: str, asofs: list[str], with_segments=True) -> dict:
    if not asofs:
        return {}, {}
    lines ={"B": S.run_line("B", asofs, tag=tag), "F4": S.run_line("F4", asofs), "CAPW": S.run_line("CAPW", asofs)}
    res = {k: S.summary(v) for k, v in lines.items()}
    for other in ("F4", "CAPW"):
        d = (lines["B"].ret - lines[other].ret).to_numpy()
        res[f"B_minus_{other}"] = dict(mean_daily=float(d.mean()), ci95=S.block_bootstrap_mean(d), cum=res["B"]["ret"] - res[other]["ret"])
    if with_segments:
        segs = []
        for k, seg in enumerate(S.segments(asofs)):
            r = {ln: S.summary(S.run_line(ln, seg, tag=tag if ln == "B" else None)) for ln in ("B", "F4", "CAPW")}
            segs.append(dict(seg=k + 1, first=r["B"]["first"], last=r["B"]["last"], days=r["B"]["days"], **{ln: r[ln]["ret"] for ln in r},
                             warns_B=r["B"]["warns"]))
        res["segments"] = segs
    return res, lines


def run_leak_tests() -> tuple[int, str]:
    """tests/test_leak.py + test_isolation.py → (失敗數, 最後一行)；pytest 本身出錯 → 失敗數記 1"""
    import re, subprocess, sys
    p = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", os.path.join(C.AI, "pytest_tmp"),
                        "tests/test_leak.py", "tests/test_isolation.py"], cwd=C.AI, capture_output=True, text=True, encoding="utf-8", errors="replace")
    last = (p.stdout.strip().splitlines() or [""])[-1]
    m = re.search(r"(\d+) failed", last)
    n = int(m.group(1)) if m else (0 if p.returncode == 0 else 1)
    m2 = re.search(r"(\d+) error", last)
    return n + (int(m2.group(1)) if m2 else 0), last


def verdict(bt1, ct1, bt2, bt3, m5_all) -> dict:
    c1 = bool(bt1.get("inc_ic", {}).get("mean", -1) > 0 and bt1["inc_ic"]["nw_t"] >= THRESH["nw_t"]
              and ct1.get("inc_ic") and np.sign(ct1["inc_ic"]["mean"]) == np.sign(bt1["inc_ic"]["mean"]))
    c2 = bool((bt2.get("placebo_p", 1) < THRESH["p"]) or (bt3.get("mcnemar_p", 1) < THRESH["p"]))
    c3 = bool(m5_all["quote_rate"] >= THRESH["quote_rate"] and m5_all["tool_violations"] == 0 and m5_all["leak_test_failures"] == 0
              and m5_all["sim_invalid_days"] == 0)
    return dict(c1=c1, c2=c2, c3=c3, passed=c1 and c2 and c3)


def fmt(x, p=3, pct=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "—"
    return f"{x * 100:+.2f}%" if pct else f"{x:.{p}f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", default="sonnet")
    ap.add_argument("--compare", default="opus")
    ap.add_argument("--leak-failures", type=int, default=None, help="略過自動跑測試，直接指定防偷看測試失敗數（只供除錯）")
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    last_asof = C.td_shift(M.last_price_day(), -1)                     # 有執行日行情的最後一個決定日
    bt_days = C.td_list(C.BACKTEST_FIRST_ASOF, C.BACKTEST_LAST_ASOF)
    ct_days = C.td_list(C.CONTEST_FIRST_ASOF, last_asof)
    fx_bt, fx_ct = load_fixed(a.main, bt_days), load_fixed(a.main, ct_days)
    fx_cmp = load_fixed(a.compare, ct_days)
    missing = [d for d in bt_days + ct_days if d not in fx_bt and d not in fx_ct]
    R = dict(generated_at=dt.datetime.now(C.TZ).isoformat(timespec="seconds"), main=a.main, compare=a.compare,
             backtest=dict(asof=[bt_days[0], bt_days[-1]], have=len(fx_bt)), contest=dict(asof=[ct_days[0], ct_days[-1]], have=len(fx_ct)), missing_days=missing)
    d1bt, R["M1_backtest"] = m1(fx_bt, rng)
    d1ct, R["M1_contest"] = m1(fx_ct, rng)
    d1cmp, R["M1_contest_compare"] = m1(fx_cmp, rng)
    R["M2_backtest"], R["M2_contest"] = m2(fx_bt, rng), m2(fx_ct, rng)
    th_bt, R["M3_backtest"] = m3(fx_bt)
    th_ct, R["M3_contest"] = m3(fx_ct)
    R["M4"] = m4({**fx_bt, **fx_ct})
    R["perf_backtest"], lines_bt = perf(a.main, sorted(fx_bt))
    R["perf_contest"], lines_ct = perf(a.main, sorted(fx_ct), with_segments=False)
    if fx_cmp:
        R["perf_contest_compare"], lines_cmp = perf(a.compare, sorted(fx_cmp), with_segments=False)
    R["M5"] = m5(a.main, {**fx_bt, **fx_ct}, [L["B"] for L in (lines_bt, lines_ct) if L])
    if a.leak_failures is None:
        a.leak_failures, R["M5"]["leak_test_output"] = run_leak_tests()
    R["M5"]["leak_test_failures"] = a.leak_failures
    if fx_cmp:
        R["M5_compare"] = m5(a.compare, fx_cmp, [lines_cmp["B"]])
    R["verdict"] = verdict(R["M1_backtest"], R["M1_contest"], R["M2_backtest"], R["M3_backtest"], R["M5"])
    if missing:
        R["verdict"].update(passed=False, note=f"還有 {len(missing)} 天沒有 AI 結果，判定不算數")
    os.makedirs(C.REPORTS, exist_ok=True)
    C.jdump(R, os.path.join(C.REPORTS, "metrics.json"))
    d1bt.to_csv(os.path.join(C.REPORTS, "m1_daily_backtest.csv")); d1ct.to_csv(os.path.join(C.REPORTS, "m1_daily_contest.csv"))
    if len(d1cmp): d1cmp.to_csv(os.path.join(C.REPORTS, f"m1_daily_contest_{a.compare}.csv"))
    th_bt.to_csv(os.path.join(C.REPORTS, "m3_themes_backtest.csv"), index=False); th_ct.to_csv(os.path.join(C.REPORTS, "m3_themes_contest.csv"), index=False)
    for nm, L in (("backtest", lines_bt), ("contest", lines_ct)):
        if L:
            pd.DataFrame({k: v.nav_plus_pot for k, v in L.items()}).to_csv(os.path.join(C.REPORTS, f"nav_{nm}.csv"))
    write_md(R)
    print(json.dumps(R["verdict"], ensure_ascii=False))
    return 0


def write_md(R):
    v = R["verdict"]; b1, c1, k1 = R["M1_backtest"], R["M1_contest"], R["M1_contest_compare"]
    ok = lambda x: "通過" if x else "未通過"
    L = [f"# 組 B（AI 全權）回測判定", "", f"> 產生於 {R['generated_at']}，`ai_branch/evaluate.py`。標準見交接文件 §2（看結果前寫死）。"
         f"主模型 {R['main']}，比賽期對照 {R['compare']}。", "",
         f"## 結論：**{'通過' if v['passed'] else '未通過'}**", "",
         f"| 條件 | 結果 |", "|---|---|",
         f"| 1. 回測期 M1 增量 IC > 0、NW t ≥ 2.0，比賽期同號 | {ok(v['c1'])}（回測 {fmt(b1.get('inc_ic', {}).get('mean'), 4)}，t = {fmt(b1.get('inc_ic', {}).get('nw_t'), 2)}；"
         f"比賽期 {fmt((c1.get('inc_ic') or {}).get('mean'), 4)}） |",
         f"| 2. 回測期 M2 或 M3 單尾 p < 0.05 | {ok(v['c2'])}（M2 p = {fmt(R['M2_backtest'].get('placebo_p'), 3)}；M3 p = {fmt(R['M3_backtest'].get('mcnemar_p'), 3)}） |",
         f"| 3. 引用 ≥ 95%、防偷看違規 0、修正後合規 | {ok(v['c3'])}（引用 {fmt(R['M5']['quote_rate'], 3)}；工具違規 {R['M5']['tool_violations']}；"
         f"防偷看測試失敗 {R['M5']['leak_test_failures']}；模擬無效日 {R['M5']['sim_invalid_days']}） |", ""]
    if v.get("note"):
        L += [f"- 注意：{v['note']}", ""]
    if R["missing_days"]:
        L += [f"- 缺少 AI 結果 {len(R['missing_days'])} 天（{R['missing_days'][0]}～{R['missing_days'][-1]}），結果不完整。", ""]
    L += ["## M1 選股辨別力（AI 分數 vs 之後 5 日報酬，橫斷面排名相關）", "",
          "| | 回測期 | 比賽期（主模型） | 比賽期（對照模型） |", "|---|---|---|---|"]
    for k, lab in (("ic", "AI 原始 IC"), ("inc_ic", "AI 增量 IC（控制四因子、20 日報酬）"), ("f4_ic", "四因子 IC"), ("mom_ic", "20 日動能 IC")):
        cell = lambda m: "—" if not m.get(k) else f"{m[k]['mean']:+.4f}（t {fmt(m[k]['nw_t'], 2)}，{m[k]['days']} 天）"
        L.append(f"| {lab} | {cell(b1)} | {cell(c1)} | {cell(k1)} |")
    L += ["", f"- 安慰劑（同日打亂 1,000 次）：回測期增量 IC 單尾 p = {fmt(b1.get('placebo_p_inc'), 3)}，原始 IC p = {fmt(b1.get('placebo_p_ic'), 3)}。",
          f"- 回測期增量 IC 平均的 95% 信賴區間（區塊 bootstrap，5 日一塊，10,000 次）：{fmt((b1.get('ic_ci95') or [None, None])[0], 4)}～{fmt((b1.get('ic_ci95') or [None, None])[1], 4)}。",
          "- 比賽期能評分的天數少（5 日報酬要等到決定日後第 6 個交易日），同號只是弱證據。", ""]
    m2b, m2c = R["M2_backtest"], R["M2_contest"]
    L += ["## M2 避開壞股（避開名單 5 日報酬 − 150 檔等權）", "", "| | 回測期 | 比賽期 |", "|---|---|---|",
          f"| 天數 | {m2b.get('days')} | {m2c.get('days')} |", f"| 平均超額報酬 | {fmt(m2b.get('excess_mean'), pct=True)} | {fmt(m2c.get('excess_mean'), pct=True)} |",
          f"| 安慰劑單尾 p | {fmt(m2b.get('placebo_p'))} | {fmt(m2c.get('placebo_p'))} |", f"| 落後的天數比例 | {fmt(m2b.get('hit_rate'))} | {fmt(m2c.get('hit_rate'))} |", ""]
    m3b, m3c = R["M3_backtest"], R["M3_contest"]
    L += ["## M3 抓風口（題材成分股 vs 150 檔，AI 自訂期限）", "", "| | 回測期 | 比賽期 |", "|---|---|---|",
          f"| 題材數（去重後）／已到期評分 | {m3b.get('themes')}／{m3b.get('scored')} | {m3c.get('themes')}／{m3c.get('scored', 0)} |",
          f"| AI 命中率 | {fmt(m3b.get('ai_hit_rate'))} | {fmt(m3c.get('ai_hit_rate'))} |", f"| 動能對照命中率 | {fmt(m3b.get('mom_hit_rate'))} | {fmt(m3c.get('mom_hit_rate'))} |",
          f"| McNemar 單尾 p（AI 對 動能） | {fmt(m3b.get('mcnemar_p'))}（{m3b.get('mcnemar_b')}:{m3b.get('mcnemar_c')}） | {fmt(m3c.get('mcnemar_p'))} |", ""]
    L += ["## M4 大盤風險（隔日加權指數報酬，只描述）", "", "| 等級 | 天數 | 平均 | 標準差 | 平均絕對值 |", "|---|---|---|---|---|"]
    for k in ("低", "中", "高"):
        x = R["M4"].get(k)
        if x:
            L.append(f"| {k} | {x['days']} | {fmt(x['mean'], pct=True)} | {x['std'] * 100:.2f}% | {x['mean_abs'] * 100:.2f}% |")
    m5 = R["M5"]
    L += ["", "## M5 推理可信度", "", f"- 引用：{m5['quotes_ok']}/{m5['quotes']}（{fmt(m5['quote_rate'])}）。作廢：±2 分數 {m5['void_strong']}、避開 {m5['void_avoid']}、題材 {m5['void_theme']}。",
          f"- 工具／防偷看：CLI 工具違規 {m5['tool_violations']}；防偷看測試失敗 {m5['leak_test_failures']}（−1 = 未提供）。",
          f"- 組合修正 {m5['fixes']} 次；修正後模擬無效日 {m5['sim_invalid_days']}、警告 {m5['sim_warns']}。"]
    if "M5_compare" in R:
        c = R["M5_compare"]; L.append(f"- 對照模型：引用 {c['quotes_ok']}/{c['quotes']}，工具違規 {c['tool_violations']}，修正 {c['fixes']} 次。")
    L += ["", "## 投資組合績效（照列，不是通過條件）", "", "| 期間 | 線 | 報酬 | 最大回檔 | 換手（倍） | 成本 | 無效日 |", "|---|---|---|---|---|---|---|"]
    for nm, key in (("回測期", "perf_backtest"), ("比賽期", "perf_contest"), ("比賽期（對照模型）", "perf_contest_compare")):
        P = R.get(key)
        if not P:
            continue
        for ln in ("B", "F4", "CAPW"):
            s = P[ln]
            L.append(f"| {nm} {s['first']}–{s['last']} | {ln} | {fmt(s['ret'], pct=True)} | {fmt(s['mdd'], pct=True)} | {s['turnover']:.2f} | {fmt(s['cost'], pct=True)} | {s['invalid_days']} |")
        for o in ("F4", "CAPW"):
            d = P[f"B_minus_{o}"]
            L.append(f"| {nm} | B − {o} | {fmt(d['cum'], pct=True)} | 每日差 95% CI {fmt(d['ci95'][0], pct=True)}～{fmt(d['ci95'][1], pct=True)} | | | |")
    if R["perf_backtest"].get("segments"):
        L += ["", "比賽格式（每段 24 個交易日、從現金開始）：", "", "| 段 | 期間 | 天數 | B | F4 | CAPW |", "|---|---|---|---|---|---|"]
        for s in R["perf_backtest"]["segments"]:
            L.append(f"| {s['seg']} | {s['first']}–{s['last']} | {s['days']} | {fmt(s['B'], pct=True)} | {fmt(s['F4'], pct=True)} | {fmt(s['CAPW'], pct=True)} |")
    L += ["", "## 限制", "",
          "- 回測期沒有官方重大訊息（OpenAPI 只有最新一期），只用鉅亨網新聞；鉅亨網文章發布後可能被編修，摘錄可能含少量發布後才加入的內容。",
          "- 模型訓練資料到 2026-06，回測期在其之後；提示詞也要求不使用記憶，但無法完全排除。",
          "- B 線的目標權重由 AI 決定，換股與股數由正式引擎的交易規則（2% 換手門檻、官方公式、事前預算）產生。",
          "- 各段（24 日）與連續線用同一份每日 AI 決定（AI 看到的是自己前一天的目標組合，不是各段的帳本）。", ""]
    with open(os.path.join(C.REPORTS, "verdict.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    raise SystemExit(main())
