"""
P10 S2 回歸 (計畫 v2 §7.1)。--part r2 | r4 | r6 | r7 | summarize ; 每部分獨立行程。輸出 outputs/p10/regression_*.json
"""
import argparse, glob, json, os, re, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p10_common as PC

ap = argparse.ArgumentParser(); ap.add_argument("--part", required=True); args = ap.parse_args()
PC.verify_plan()
FOLDS = [(str(y), f"{y - 1}-12-31", f"{y}-01-01", f"{y}-12-31") for y in range(2020, 2025)] + [("2025-26_viewed", "2024-12-31", "2025-01-01", "2026-10-14")]
same = lambda a, b: bool(np.array_equal(np.nan_to_num(a, nan=-9e9), np.nan_to_num(b, nan=-9e9)))

if args.part == "r2":
    from src.engine.data import load_market
    from src.engine.run import simulate
    from src.engine.decide import EngineConfig
    md, _ = load_market("pit", "cash")
    W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]
    rows = []
    for tag, win in (("main_2020_2024", PC.seasons(md.dates, "2019-12-31", "2024-12-31")), ("viewed_2025_2026", PC.seasons(md.dates, "2024-12-31", "2026-10-14"))):
        for nm, (S, kw) in {"E0": (np.where(md.eligible, 0.0, np.nan), dict(lam=0.0)), "F4": (W["F4"], {})}.items():
            cfg = EngineConfig(**{**dict(lam=1.0, n=22, robust_sell_failures=1), **kw, "buy_cost": 0.001425, "sell_cost": 0.004425})
            for a, b in win:
                o, _, _ = simulate(md, S, a, b, cfg, dividend_mode="official", stop_on_dq=True)
                rows.append(dict(window=tag, strategy=nm, decision=str(a.date()), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1))
    R = pd.DataFrame(rows); O = pd.read_csv(os.path.join(RV, "outputs", "p5", "seasons.csv"), encoding="utf-8-sig"); O["decision"] = O.decision.astype(str)
    M = R.merge(O[["window", "strategy", "decision", "ret"]], on=["window", "strategy", "decision"], suffixes=("", "_p5"))
    res = dict(n=len(M), max_abs_diff=float((M.ret - M.ret_p5).abs().max()), pass_=len(M) == 130 and float((M.ret - M.ret_p5).abs().max()) < 1e-9)
elif args.part == "r4":
    I = json.load(open(os.path.join(RV, "outputs", "p9", "inputs_manifest.json"), encoding="utf-8"))
    bad = []
    for r in I["files"]:
        if r["kind"] in ("handoff", "baseline_scores", "baseline_folds", "engine", "v3_cache", "supplement"):
            p = os.path.join(PC.ROOT, r["path"])
            if not os.path.exists(p) or PC.sha256_raw(p) != r["sha256_raw"]: bad.append(r["path"])
    res = dict(n_checked=sum(r["kind"] in ("handoff", "baseline_scores", "baseline_folds", "engine", "v3_cache", "supplement") for r in I["files"]),
               mismatched=bad, plan=PC.verify_plan(), pass_=not bad)
    # R8: p9 程式雜湊 (只比對 JSON 內已有的鍵, LF 正規化)
    C9 = json.load(open(os.path.join(RV, "outputs", "p9", "CODE_SHA256.json"), encoding="utf-8"))["files"]
    diff8 = [k for k, v in C9.items() if not os.path.exists(os.path.join(PC.ROOT, k)) or PC.sha256_file(os.path.join(PC.ROOT, k)) != v]
    res["R8"] = dict(n=len(C9), changed=diff8, pass_=not diff8)
    res["pass_"] = res["pass_"] and res["R8"]["pass_"]
elif args.part == "r6":
    from src.engine.data import load_market
    from src.research import p9_models as MD, p10_a as PA
    md, _ = load_market("pit", "cash")
    D = MD.load_data(md, PC.feature_list("model235")); X = MD.ranked_features(D); Y = MD.ranked_label(D["y5"], D["el"])
    out = PA.run_fold(X, Y, D, FOLDS[2], v1_mode=True)
    V1 = pd.read_pickle(os.path.join(RV, "outputs", "p9", "scores_models.pkl"))["scores"]["LGB_SCORE"]
    t = (D["dates"] >= pd.Timestamp(FOLDS[2][2])) & (D["dates"] <= pd.Timestamp(FOLDS[2][3]))
    res = dict(fold=FOLDS[2][0], pass_=same(out["scores"]["LGB_SCORE_v1mode"][t], V1[t]))
elif args.part == "r7":
    from src.research import p10_c as CC
    env = CC.CEnv()
    W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]["F4"]
    eq = {}
    for f in FOLDS:
        S, t = CC.f4_repro(env, f); eq[f[0]] = same(S[t], W[t])
    st = env.start
    r9 = bool(np.array_equal(env.G["EL_SEL"][st:], env.md.eligible[st:]))
    res = dict(R7=eq, R9=r9, pass_=all(eq.values()) and r9)
elif args.part == "summarize":
    out = {}
    logp = max(glob.glob(os.path.join(PC.OUT, "logs", "*pytest_r1*.log")), key=os.path.getmtime, default="")
    txt = open(logp, encoding="utf-8", errors="replace").read() if logp else ""
    last = txt.strip().splitlines()[-1] if txt.strip() else ""
    cnt = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|skipped|errors?)", last)}
    fails = sorted(set(re.findall(r"FAILED (tests/[^ ]+)", txt)))
    expect = {"tests/test_live.py::test_first_day_ok_and_idempotent", "tests/test_live.py::test_foreign_feed_missing_degrades_but_valid",
              "tests/test_live.py::test_quotes_missing_blocks_prices", "tests/test_live.py::test_dplan_tamper_detected"}
    out["R1"] = dict(counts=cnt, failed=fails, pass_=cnt.get("passed") == 64 and set(f.split(" ")[0] for f in fails) == expect)
    for k in ("r2", "r4", "r6", "r7"):
        p = os.path.join(PC.OUT, f"regression_{k}.json")
        out[k.upper()] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else dict(pass_=False, note="missing")
    out["ALL_PASS"] = all(v["pass_"] for v in out.values() if isinstance(v, dict))
    PC.write_json("regression.json", out); PC.trial_log("S2", "PASS" if out["ALL_PASS"] else "FAIL",
                                                        reason=";".join(k for k, v in out.items() if isinstance(v, dict) and not v["pass_"]))
    print(json.dumps({k: (v["pass_"] if isinstance(v, dict) else v) for k, v in out.items()}), flush=True)
    sys.exit(0 if out["ALL_PASS"] else 1)
if args.part != "summarize":
    PC.write_json(f"regression_{args.part}.json", res); print(args.part, res.get("pass_"), flush=True); sys.exit(0 if res["pass_"] else 1)
