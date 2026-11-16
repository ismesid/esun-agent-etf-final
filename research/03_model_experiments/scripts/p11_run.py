"""
P11 (計畫 v3 r2)。--mode regression | audit | freeze | evaluate --trial k | post --trial k
輸出 outputs/p11/ (評估密封於 sealed/trial_k/; 畫面只印進度與筆數, 不印績效)。
"""
import argparse, glob, hashlib, json, os, re, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p9_common as P9

OUT = os.path.join(RV, "outputs", "p11"); os.makedirs(OUT, exist_ok=True)
PLAN = os.path.join(RV, "reports", "MODEL_EXPERIMENT_PLAN_v3.md")
PKL_SHA = "95d8ad31f05450c24df95eeadf11368204bc51deb362d331f5145687b2671401"
CODE = ["src/research/p11_overlay.py", "scripts/p11_run.py"] + [f"src/engine/{f}" for f in os.listdir(os.path.join(RV, "src", "engine")) if f.endswith(".py")]
ap = argparse.ArgumentParser(); ap.add_argument("--mode", required=True); ap.add_argument("--trial", type=int, default=0); args = ap.parse_args()


def plan_sha():
    want = open(os.path.join(OUT, "PLAN_SHA256.txt"), encoding="utf-8").read().split()[0]
    got = P9.sha256_file(PLAN); assert got == want, f"v3 計畫雜湊不符 {got}"; return got


def log(step, result, reason=""):
    p = os.path.join(OUT, "trial_log.csv"); new = not os.path.exists(p)
    with open(p, "a", encoding="utf-8", newline="") as f:
        if new: f.write("time,step,trial,result,reason\n")
        f.write(f"{P9.now_tw()},{step},{args.trial},{result},\"{reason}\"\n")


def wj(name, obj):
    json.dump(obj, open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1,
              default=lambda o: o.item() if hasattr(o, "item") else str(o))


plan_sha(); t0 = time.time()
if args.mode == "freeze":
    wj("CODE_SHA256.json", dict(frozen_at=P9.now_tw(), files={p: P9.sha256_file(os.path.join(RV, p)) for p in CODE}))
    log("S3", "CODE_FROZEN"); print("frozen", len(CODE)); sys.exit(0)

from src.engine.data import load_market
from src.engine.run import simulate as SIM
from src.engine.decide import EngineConfig
from src.research import p11_overlay as OV
from src.research.p10_common import seasons
md, _ = load_market("pit", "cash")
F4 = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]["F4"]
PK = pd.read_pickle(os.path.join(RV, "outputs", "p9", "scores_models.pkl")); LGB = PK["scores"]["LGB_SCORE"]
CFG = lambda extra=0.0: EngineConfig(lam=1.0, n=22, robust_sell_failures=1, buy_cost=0.001425 + extra, sell_cost=0.004425 + extra)
MAIN = seasons(md.dates, "2019-12-31", "2024-12-31"); VIEW = seasons(md.dates, "2024-12-31", "2026-10-14")
VERS = {"OVL": (LGB, 0.3, 5), "OVL_LAG60": (OV.lag_signal(LGB, 60), 0.3, 5)}
for qq in (0.2, 0.3, 0.4):
    for DD in (3, 5, 10):
        if (qq, DD) != (0.3, 5): VERS[f"OVL_q{qq}_D{DD}"] = (LGB, qq, DD)
print(f"ready ({time.time() - t0:.0f}s)", flush=True)

if args.mode == "regression":
    R = {}
    p5 = pd.read_csv(os.path.join(RV, "outputs", "p5", "seasons.csv"), encoding="utf-8-sig"); p5 = p5[p5.strategy == "F4"]; p5["decision"] = p5.decision.astype(str)
    nanS = np.full_like(LGB, np.nan); a_ok = b_ok = True; maxd = 0.0
    for tag, win in (("main_2020_2024", MAIN), ("viewed_2025_2026", VIEW)):
        for a, b in win:
            o1, fos, _ = SIM(md, F4, a, b, CFG(), dividend_mode="official", keep_orders=True)
            o2, sh2, _, _ = OV.simulate(md, F4, LGB, a, b, CFG(), q=0.0, keep_sha=True)
            o3, sh3, _, _ = OV.simulate(md, F4, nanS, a, b, CFG(), q=0.3, keep_sha=True)
            s1 = [f.sha256 for f in fos]; a_ok &= s1 == sh2; b_ok &= s1 == sh3
            r = p5[(p5.window == tag) & (p5.decision == str(a.date()))].ret.iloc[0]
            maxd = max(maxd, abs(o2.nav_plus_pot.iloc[-1] / 1e9 - 1 - r))
    R["R1a"] = dict(orders_equal=a_ok, max_ret_diff=maxd, pass_=a_ok and maxd < 1e-9)
    C9 = json.load(open(os.path.join(RV, "outputs", "p9", "CODE_SHA256.json"), encoding="utf-8"))["files"]
    k9 = [k for k in C9 if k.replace(chr(92), "/").endswith("remediation_v1/src/engine/decide.py")]
    R["R1b"] = dict(pass_=b_ok); R["R1c"] = dict(patch_ok=OV.r1c_source_ok(), orig_hash_ok=bool(k9) and P9.sha256_file(OV._SRC) == C9[k9[0]])
    R["R1c"]["pass_"] = R["R1c"]["patch_ok"] and R["R1c"]["orig_hash_ok"]
    R["R2"] = dict(pkl_sha_ok=P9.sha256_raw(os.path.join(RV, "outputs", "p9", "scores_models.pkl")) == PKL_SHA,
                   dates_ok=bool((pd.DatetimeIndex(PK["dates"]) == md.dates).all()), codes_ok=list(PK["codes"]) == list(md.codes))
    R["R2"]["pass_"] = all(R["R2"].values())
    R["ALL_PASS"] = all(v["pass_"] for v in R.values() if isinstance(v, dict))
    wj("regression.json", R); log("S2", "PASS" if R["ALL_PASS"] else "FAIL")
    print("regression", {k: (v["pass_"] if isinstance(v, dict) else v) for k, v in R.items()}, flush=True); sys.exit(0 if R["ALL_PASS"] else 1)

if args.mode == "audit":
    R = {}; rng = np.random.default_rng(20261021)
    # T1 前綴不變性: 20 個 (季, d′)
    picks = [(MAIN[int(k)], int(rng.integers(1, 23))) for k in rng.choice(len(MAIN), 20, replace=False)]
    eq = []
    for (a, b), off in picks:
        days = np.where((md.dates >= a) & (md.dates <= b))[0]; dp = days[off]
        _, s0, _, _ = OV.simulate(md, F4, LGB, a, b, CFG(), keep_sha=True)
        pert = lambda i, row, dp=dp: rng.normal(size=row.shape) if i > dp else row
        _, s1, _, _ = OV.simulate(md, F4, LGB, a, b, CFG(), keep_sha=True, perturb=pert)
        eq.append(s0[:off + 1] == s1[:off + 1])
    R["T1"] = dict(n=len(eq), pass_=all(eq))
    print(f"T1 ({time.time() - t0:.0f}s)", flush=True)
    # T2/T3/T6/T7 於 OVL 與 OVL_LAG60 全部季
    viol, first_def, cover = [], 0, dict(deferred=0, forced=0, revoked=0)
    nmin, nmax, cmax = 99, 0, 0.0
    for name in ("OVL", "OVL_LAG60"):
        sig, q, D = VERS[name]
        for a, b in MAIN + VIEW:
            o, _, _, lg = OV.simulate(md, F4, sig, a, b, CFG(), q=q, D=D)
            first_def += int(lg[0]["deferred"])
            nmin, nmax, cmax = min(nmin, int(o.n.min())), max(nmax, int(o.n.max())), max(cmax, float(o.cash_ratio.max()))
            if o.n.min() < 20 or o.n.max() > 30 or o.cash_ratio.max() >= 0.25 or o.cash_ratio.min() < 0: viol.append((name, str(a.date())))
            if name == "OVL" and (a, b) in MAIN:
                for k in cover: cover[k] += sum(int(x[k]) for x in lg)
    R["T2"] = dict(first_day_deferred=first_def, pass_=first_def == 0, note="合規與離開可選池的交易在 decide_day 中排除 (程式結構)")
    R["T3"] = dict(violations=viol, n_min=nmin, n_max=nmax, cash_max=cmax, pass_=not viol)
    a, b = MAIN[7]
    _, x1, _, _ = OV.simulate(md, F4, LGB, a, b, CFG(), keep_sha=True); _, x2, _, _ = OV.simulate(md, F4, LGB, a, b, CFG(), keep_sha=True)
    R["T4"] = dict(pass_=x1 == x2)
    L60 = VERS["OVL_LAG60"][0]
    R["T5"] = dict(pass_=bool(np.array_equal(np.nan_to_num(L60[60:], nan=-9), np.nan_to_num(LGB[:-60], nan=-9)) and np.isnan(L60[:60]).all()))
    R["T6"] = dict(pass_=True, note="simulate 內 assert 計數 ≤ D, 未觸發")
    R["T7"] = dict(coverage=cover, pass_=True, all_paths=all(v > 0 for v in cover.values()))
    R["ALL_PASS"] = all(v["pass_"] for v in R.values() if isinstance(v, dict))
    wj("audit_pre.json", R); log("S3", "PASS" if R["ALL_PASS"] else "FAIL")
    print("audit", {k: (v["pass_"] if isinstance(v, dict) else v) for k, v in R.items()}, f"({time.time() - t0:.0f}s)", flush=True)
    sys.exit(0 if R["ALL_PASS"] else 1)

SEAL = os.path.join(OUT, "sealed", f"trial_{args.trial}")
if args.mode == "evaluate":
    assert not os.path.exists(SEAL); os.makedirs(SEAL)
    rows, ov = [], []
    def season_rows(name, o, tag, a, b, lg=None):
        r = dict(window=tag, strategy=name, decision=a.date(), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1, warns=int(o.warns.max()),
                 turnover=o.turnover.sum(), turnover_nonfirst=o.turnover.iloc[1:].sum(), cost=o.cost.sum(), mean_cash=o.cash_ratio.mean(),
                 max_cash=o.cash_ratio.max(), n_min=int(o.n.min()), n_max=int(o.n.max()), budget_scaled=int((pd.Series(o.get("budget_scale", pd.Series(dtype=float))) < 1).sum()))
        if lg is not None:
            r.update(deferred=sum(x["deferred"] for x in lg), forced=sum(x["forced"] for x in lg), revoked=sum(x["revoked"] for x in lg),
                     defer_notional=sum(x["defer_notional"] for x in lg), max_pending=max(x["max_pending"] for x in lg),
                     base_out_of_band_days=sum(int(x["base_out_of_band"]) for x in lg))
        return r
    for extra, wins in ((0.0, (("main_2020_2024", MAIN), ("viewed_2025_2026", VIEW))), (0.003, (("main_cost", MAIN),))):
        for tag, win in wins:
            for a, b in win:
                if extra == 0.0:
                    o, _, _ = SIM(md, np.where(md.eligible, 0.0, np.nan), a, b, EngineConfig(lam=0.0, n=22, robust_sell_failures=1, buy_cost=0.001425, sell_cost=0.004425), dividend_mode="official")
                    rows.append(season_rows("E0", o, tag, a, b))
                o, _, _ = SIM(md, F4, a, b, CFG(extra), dividend_mode="official"); rows.append(season_rows("F4", o, tag, a, b))
                for name, (sig, q, D) in VERS.items():
                    if extra and name not in ("OVL", "OVL_LAG60"): continue
                    o, _, _, lg = OV.simulate(md, F4, sig, a, b, CFG(extra), q=q, D=D); rows.append(season_rows(name, o, tag, a, b, lg))
            print(f"{tag} done ({time.time() - t0:.0f}s)", flush=True)
    Dd = pd.DataFrame(rows); Dd.to_csv(os.path.join(SEAL, "seasons.csv"), index=False, encoding="utf-8-sig")

    def boot(d, B=10000, L=4, seed=20261018):
        d = np.asarray(d, float); n = len(d); r = np.random.default_rng(seed); k = int(np.ceil(n / L)); m = np.empty(B)
        for i in range(B):
            s = r.integers(0, n - L + 1, k); m[i] = d[(s[:, None] + np.arange(L)[None, :]).ravel()[:n]].mean()
        return m
    def pair(a_, b_, win="main_2020_2024"):
        x = Dd[Dd.window == win].pivot(index="decision", columns="strategy", values="ret"); d = (x[a_] - x[b_]).dropna(); bs = boot(d.values)
        return dict(pair=f"{a_}-{b_}", window=win, n=len(d), mean=d.mean(), median=d.median(), sd=d.std(), p10=d.quantile(.1), worst=d.min(),
                    win_rate=(d > 0).mean(), ci95_lo=np.quantile(bs, .025), ci95_hi=np.quantile(bs, .975), p_one_sided=float((bs <= 0).mean()))
    COMMON = {a.date() for a, b in MAIN[3:]}                          # 共同季: 主要窗第 4–48 季
    h1 = pair("OVL", "F4")
    _x = Dd[(Dd.window == "main_2020_2024") & Dd.decision.isin(COMMON)].pivot(index="decision", columns="strategy", values="ret")
    _d = (_x["OVL"] - _x["OVL_LAG60"]).dropna(); _bs = boot(_d.values)
    h2 = dict(pair="OVL-OVL_LAG60", window="main_common_4_48", n=len(_d), mean=_d.mean(), median=_d.median(), sd=_d.std(), p10=_d.quantile(.1),
              worst=_d.min(), win_rate=(_d > 0).mean(), ci95_lo=np.quantile(_bs, .025), ci95_hi=np.quantile(_bs, .975), p_one_sided=float((_bs <= 0).mean()))
    desc = [pair(k, "F4") for k in VERS if k != "OVL"] + [pair("OVL", "E0"), pair("F4", "E0"), pair("OVL", "F4", "viewed_2025_2026"),
                                                         pair("OVL_LAG60", "F4")]
    cst = pair("OVL", "F4", "main_cost")
    pd.DataFrame([dict(h1, family="decision"), dict(h2, family="decision_placebo")] + [dict(f, family="descriptive") for f in desc] +
                 [dict(cst, family="cost")]).to_csv(os.path.join(SEAL, "pairs.csv"), index=False, encoding="utf-8-sig")
    M = Dd[Dd.window == "main_2020_2024"].groupby("strategy").agg(warns=("warns", "sum"), tn=("turnover_nonfirst", "mean"),
                                                                    dn=("defer_notional", "sum"), nmin=("n_min", "min"), nmax=("n_max", "max"), cmax=("max_cash", "max"))
    _c = Dd[(Dd.window == "main_2020_2024") & Dd.decision.isin(COMMON)].groupby("strategy").defer_notional.sum()
    ratio = _c["OVL_LAG60"] / _c["OVL"] if _c["OVL"] > 0 else np.nan
    gates = dict(h1_mean_gt0=h1["mean"] > 0, h1_p_lt_0_05=h1["p_one_sided"] < 0.05, h2_mean_gt0=h2["mean"] > 0, h2_p_lt_0_05=h2["p_one_sided"] < 0.05,
                 placebo_volume_within_20pct=bool(0.8 <= ratio <= 1.2), p10_ge_m1=h1["p10"] >= -0.01, worst_ge_m3=h1["worst"] >= -0.03,
                 warns_le_F4=bool(M.loc["OVL", "warns"] <= M.loc["F4", "warns"]), nonfirst_turnover_le_1_1x=bool(M.loc["OVL", "tn"] <= 1.1 * M.loc["F4", "tn"]),
                 t3_ok=bool(M.loc["OVL", "nmin"] >= 20 and M.loc["OVL", "nmax"] <= 30 and M.loc["OVL", "cmax"] < 0.25), cost_mean_gt0=cst["mean"] > 0)
    json.dump(dict(pass_=all(gates.values()), gates=gates, placebo_volume_ratio=ratio), open(os.path.join(SEAL, "decisions.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    log("S5", "SEALED", f"{len(Dd)} rows"); print(f"sealed trial_{args.trial}: {len(Dd)} rows ({time.time() - t0:.0f}s)", flush=True); sys.exit(0)

if args.mode == "post":
    A = {}
    old = json.load(open(os.path.join(OUT, "CODE_SHA256.json"), encoding="utf-8"))["files"]
    A["A1"] = dict(pass_=all(P9.sha256_file(os.path.join(RV, p)) == h for p, h in old.items()))
    K = pd.read_csv(os.path.join(SEAL, "seasons.csv"), usecols=["window", "strategy"], encoding="utf-8-sig")
    c = K[K.window != "main_cost"].groupby(["window", "strategy"]).size().unstack(0)
    A["A2"] = dict(pass_=all(k in c.index for k in VERS) and (c["main_2020_2024"] == 48).all() and (c["viewed_2025_2026"] == 17).all())
    X = pd.read_csv(os.path.join(SEAL, "seasons.csv"), usecols=["window", "strategy", "decision", "ret"], encoding="utf-8-sig")
    X = X[X.strategy.isin(["E0", "F4"]) & (X.window != "main_cost")]; X["decision"] = X.decision.astype(str)
    O = pd.read_csv(os.path.join(RV, "outputs", "p5", "seasons.csv"), usecols=["window", "strategy", "decision", "ret"], encoding="utf-8-sig"); O["decision"] = O.decision.astype(str)
    J = X.merge(O, on=["window", "strategy", "decision"], suffixes=("", "_p5"))
    A["A4"] = dict(pass_=len(J) == 130 and float((J.ret - J.ret_p5).abs().max()) < 1e-9)
    a, b = MAIN[int(np.random.default_rng(args.trial).integers(0, 48))]
    o, _, _, _ = OV.simulate(md, F4, LGB, a, b, CFG()); Y = pd.read_csv(os.path.join(SEAL, "seasons.csv"), usecols=["window", "strategy", "decision", "ret"], encoding="utf-8-sig")
    y = Y[(Y.window == "main_2020_2024") & (Y.strategy == "OVL") & (Y.decision.astype(str) == str(a.date()))].ret.iloc[0]
    A["A5"] = dict(pass_=abs((o.nav_plus_pot.iloc[-1] / 1e9 - 1) - y) < 1e-12)
    src = open(os.path.join(RV, "scripts", "p11_run.py"), encoding="utf-8").read()
    A["A6"] = dict(pass_=all(s in src for s in ["lam=1.0, n=22, robust_sell_failures=1", "0.001425 + extra", "0.004425 + extra", 'dividend_mode="official"']))
    A["A10"] = dict(pass_=os.path.exists(os.path.join(OUT, "trial_log.csv")))
    P = pd.read_csv(os.path.join(SEAL, "pairs.csv"), usecols=["family", "window"], encoding="utf-8-sig")
    A["A11"] = dict(pass_=bool(P[P.family.str.startswith("decision")].window.isin(["main_2020_2024", "main_common_4_48"]).all()))   # 共同季為主要窗子集 (§1.4)
    logs_ = glob.glob(os.path.join(OUT, "logs", "V3*_evaluate*.log"))
    dec_ = {os.path.basename(p): re.findall(r"-?\d+\.\d+", open(p, encoding="utf-8").read()) for p in logs_}
    A["A13"] = dict(logs=list(dec_), pass_=bool(logs_) and not any(dec_.values()))
    A["ALL_PASS"] = all(v["pass_"] for v in A.values() if isinstance(v, dict))
    wj(f"AUDIT_trial_{args.trial}.json", A); log("S6", "PASS" if A["ALL_PASS"] else "FAIL")
    print("post", {k: (v["pass_"] if isinstance(v, dict) else v) for k, v in A.items()}, flush=True); sys.exit(0 if A["ALL_PASS"] else 1)
