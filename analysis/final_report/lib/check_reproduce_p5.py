"""接線檢查：用 bridge 重跑 P5 2020–24 的 E0、F4（step 25，同 p5_run_experiments.py），和 P5 seasons.csv 比對。
只重現已知結果，不產生新結論。用法：python analysis/final_report/lib/check_reproduce_p5.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import bridge as B

md, P = B.load_market("pit")
W = B.load_wf_scores()
zero = np.where(md.eligible, 0.0, np.nan)
F4 = B.align_scores(W, "F4", md)
ref = pd.read_csv(os.path.join(B.REM_OUT, "p5", "seasons.csv"))
ref = ref[(ref.window == "main_2020_2024") & ref.strategy.isin(["E0", "F4"])]
win = B.seasons(md, "2019-12-31", "2024-12-31", step=25)
rows = []
for nm, S, kw in [("E0", zero, dict(lam=0.0)), ("F4", F4, {})]:
    for a, b in win:
        o, st = B.simulate(md, S, a, b, B.cfg(**kw))
        rows.append(dict(strategy=nm, decision=str(a.date()), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1))
mine = pd.DataFrame(rows)
m = mine.merge(ref[["strategy", "decision", "ret"]], on=["strategy", "decision"], suffixes=("", "_p5"))
m["diff"] = (m.ret - m.ret_p5).abs()
print(f"seasons {len(win)}, matched {len(m)}/{len(mine)}, max|diff| {m['diff'].max():.2e}")
print(m.groupby("strategy")["diff"].describe().to_string())
m.to_csv(os.path.join(B.OUT, "check_reproduce_p5.csv"), index=False)
