"""Coverage of every registered feature, before registration: how many of the 150 have the feature, the controls and
the label on each date, per year and per test. Uses no relation between feature and return (no IC, no slope);
it only counts non-missing cells, so it can be read before the test is registered.

    py -3.14 trial_long_coverage.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from graphfeat.family import build_operator, select
from trial_long import SPEC, prepare


def main() -> None:
    R, label, t0, window, controls, E, groups = prepare(synthetic=False)
    dates = R.index[window]
    Rw = R.loc[dates]
    X = Rw.to_numpy(float)
    have_ctl = np.ones((len(dates), len(t0)), bool)
    for c in SPEC["controls"]:
        have_ctl &= controls[c].loc[dates].notna().to_numpy()
    have_lab = label.reindex(index=dates, columns=t0).notna().to_numpy()
    grp = select(E, relation="same_group")
    rows = []
    for spec in SPEC["tests"]:
        sel = select(E, **spec["edges"])
        op = build_operator(sel, dates, t0, list(Rw.columns), direction=spec["direction"], weights=spec["weights"],
                            exclude=grp if spec["exclude_group"] else None)
        f = op.apply(X).notna().to_numpy()
        n = (f & have_ctl & have_lab).sum(axis=1)
        s = pd.Series(n, index=dates)
        ok_days = s >= SPEC["min_n"]
        months_ok = ok_days.groupby(s.index.to_period("M")).any().sum()
        by_year = s.groupby(s.index.year).mean().round(1)
        rows.append(dict(test=spec["name"], edges=len(sel), days_ok=int(ok_days.sum()), months_ok=int(months_ok),
                         evaluable=bool(months_ok >= SPEC["min_months"]), mean_n_when_ok=round(float(s[ok_days].mean()), 1) if ok_days.any() else 0.0,
                         first_ok=str(s[ok_days].index[0].date()) if ok_days.any() else "-", per_year=by_year.to_dict()))
    out = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 200)
    print(out.drop(columns="per_year").to_string(index=False))
    print("\n每年平均每天可用的檔數（特徵、控制、標籤都有）：")
    print(pd.DataFrame({r["test"]: r["per_year"] for r in rows}).to_string())


if __name__ == "__main__":
    main()
