"""Does the registered test machinery work end to end? Known-answer checks on the real graph and the real date and
column layout, with synthetic returns - so nothing here relates a feature to a real return.

  null world     labels and node values are iid noise -> every slope should be ~0 and no test may pass
  planted effect label = noise + c * z(feature) with c = 0.05 -> the slope must come back clearly positive,
                 and about c / sqrt(1 + c^2 * (var of controls part)) in standardised units; here: > 0 with t >> 5
  planted effect through the placebo -> same label, but the feature rebuilt from group-relabelled values must
                 lose it (the permutation null is centred near 0)

    py -3.14 trial_long_selfcheck.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from graphfeat.family import build_operator, group_permutation, select
from graphfeat.marginal import fm_slopes, summarize_slopes
from trial_long import SPEC, prepare


def zrow(f: pd.DataFrame) -> pd.DataFrame:
    return f.sub(f.mean(axis=1), axis=0).div(f.std(axis=1), axis=0)


def main() -> None:
    R, label, t0, window, controls, E, groups = prepare(synthetic=True)
    dates = R.index[window]
    Rw = R.loc[dates]
    X = Rw.to_numpy(float)
    ctl = [controls[c].loc[dates] for c in SPEC["controls"]]
    lab = label.reindex(index=dates, columns=t0)
    grp = select(E, relation="same_group")
    rng = np.random.default_rng(7)
    print(f"{'test':14s} {'null t':>8s} {'planted t':>10s} {'planted slope':>14s} {'placebo t (planted label)':>26s}")
    for spec in SPEC["tests"]:
        if spec["role"] not in ("confirm", "descriptive"):
            continue
        op = build_operator(select(E, **spec["edges"]), dates, t0, list(Rw.columns), direction=spec["direction"], weights=spec["weights"],
                            exclude=grp if spec["exclude_group"] else None)
        feat = op.apply(X)
        null = summarize_slopes(fm_slopes(lab, feat, ctl, SPEC["min_n"]))
        planted_lab = lab + 0.05 * zrow(feat).reindex_like(lab).fillna(0.0)
        pl = summarize_slopes(fm_slopes(planted_lab, feat, ctl, SPEC["min_n"]))
        perm = group_permutation(Rw.columns, groups, rng)
        placebo = summarize_slopes(fm_slopes(planted_lab, op.apply(X[:, perm]), ctl, SPEC["min_n"]))
        print(f"{spec['name']:14s} {null['t']:+8.2f} {pl['t']:+10.2f} {pl['slope']:+14.4f} {placebo['t']:+26.2f}")


if __name__ == "__main__":
    main()
