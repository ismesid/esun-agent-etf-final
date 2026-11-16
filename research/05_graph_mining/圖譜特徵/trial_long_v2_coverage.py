"""Coverage of every v2 test, before registration: how many of the 150 have the feature(s), the controls and the label on
each date, per year and per test. Counts non-missing cells only (no IC, no slope), so it can be read before the test is
registered. Also counts the industry-code coverage that the new control depends on.

    py -3.14 trial_long_v2_coverage.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from trial_long_v2 import SPEC, build_operators, prepare


def main() -> None:
    R, label, t0, window, controls, E, groups, sector = prepare(synthetic=False)
    dates = R.index[window]
    Rw = R.loc[dates]
    X = Rw.to_numpy(float)
    have_ctl = np.ones((len(dates), len(t0)), bool)
    for c in SPEC["controls"]:
        have_ctl &= controls[c].loc[dates].notna().to_numpy()
    have_lab = label.reindex(index=dates, columns=t0).notna().to_numpy()
    ops = build_operators(E, sector, dates, t0, list(Rw.columns))
    has = {k: op.apply(X).notna().to_numpy() for k, (op, _) in ops.items()}
    print(f"T0 with an industry code: {sum(t in sector for t in t0)}/{len(t0)}; "
          f"market columns with a code: {sum(c in sector for c in Rw.columns)}/{len(Rw.columns)} "
          f"(of which TW 4-digit: {sum(c.isdigit() and len(c) == 4 for c in Rw.columns)})")
    rows = []
    for spec in SPEC["tests"]:
        f = has[spec["focus"]] & (has[spec["other"]] if spec["other"] else True)
        n = pd.Series((f & have_ctl & have_lab).sum(axis=1), index=dates)
        k = 1 + len(SPEC["controls"]) + (1 if spec["other"] else 0)
        need = max(SPEC["min_n"], 3 * k)
        ok = n >= need
        months_ok = ok.groupby(n.index.to_period("M")).any().sum()
        rows.append(dict(test=spec["name"], edges=ops[spec["focus"]][1], need=need, days_ok=int(ok.sum()), months_ok=int(months_ok),
                         evaluable=bool(months_ok >= SPEC["min_months"]), mean_n_when_ok=round(float(n[ok].mean()), 1) if ok.any() else 0.0,
                         per_year=n.groupby(n.index.year).mean().round(1).to_dict()))
    pd.set_option("display.width", 250)
    print(pd.DataFrame(rows).drop(columns="per_year").to_string(index=False))
    print("\n每年平均每天可用的檔數（特徵、控制、標籤都有）：")
    print(pd.DataFrame({r["test"]: r["per_year"] for r in rows}).to_string())


if __name__ == "__main__":
    main()
