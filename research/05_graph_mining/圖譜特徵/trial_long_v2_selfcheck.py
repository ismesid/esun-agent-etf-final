"""Does the v2 machinery work end to end? Known-answer checks on the real graph and the real date/column layout, with
synthetic returns - nothing here relates a feature to a real return.

  null world       labels and node values are iid noise -> every slope ~0
  planted effect   label = noise + 0.05 * z(focus feature) -> slope clearly positive
  placebo          same label, focus feature rebuilt from group-relabelled values -> loses it
  industry world   label = noise + 0.05 * z(sector_all_r1), no graph effect at all. Neighbours of a stock are often in its
                   industry, so a feature built from them correlates with the industry mean. With the v2 control the
                   feature's slope must be ~0; with a v1-style control (mean of the other T0 stocks only) some of it leaks
                   through - this is the alternative explanation v2 exists to test.

    py -3.14 trial_long_v2_selfcheck.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from graphfeat.family import group_permutation
from graphfeat.marginal import fm_slopes, summarize_slopes
from graphfeat.sector import sector_peer_mean_all
from trial_long_v2 import SPEC, build_operators, prepare


def zrow(f: pd.DataFrame) -> pd.DataFrame:
    return f.sub(f.mean(axis=1), axis=0).div(f.std(axis=1), axis=0)


def main() -> None:
    R, label, t0, window, controls, E, groups, sector = prepare(synthetic=True)
    dates = R.index[window]
    Rw = R.loc[dates]
    X = Rw.to_numpy(float)
    ctl = [controls[c].loc[dates] for c in SPEC["controls"]]
    lab = label.reindex(index=dates, columns=t0)
    ops = build_operators(E, sector, dates, t0, list(Rw.columns))
    rng = np.random.default_rng(11)
    sec_all = ctl[-1]
    sec_t0_only = sector_peer_mean_all(Rw.reindex(columns=t0), {t: sector[t] for t in t0 if t in sector})
    ctl_v1style = ctl[:-1] + [sec_t0_only]
    industry_lab = lab + 0.05 * zrow(sec_all).reindex_like(lab).fillna(0.0)
    print(f"{'test':22s} {'null t':>8s} {'planted t':>10s} {'planted slope':>14s} {'placebo t':>10s} "
          f"{'industry world: v2 ctl t':>25s} {'v1-style ctl t':>15s}")
    for spec in SPEC["tests"]:
        op = ops[spec["focus"]][0]
        other = [ops[spec["other"]][0].apply(X)] if spec["other"] else []
        c2 = ctl + other
        feat = op.apply(X)
        null = summarize_slopes(fm_slopes(lab, feat, c2, SPEC["min_n"]))
        planted_lab = lab + 0.05 * zrow(feat).reindex_like(lab).fillna(0.0)
        pl = summarize_slopes(fm_slopes(planted_lab, feat, c2, SPEC["min_n"]))
        placebo = summarize_slopes(fm_slopes(planted_lab, op.apply(X[:, group_permutation(Rw.columns, groups, rng)]), c2, SPEC["min_n"]))
        ind2 = summarize_slopes(fm_slopes(industry_lab, feat, c2, SPEC["min_n"]))
        ind1 = summarize_slopes(fm_slopes(industry_lab, feat, ctl_v1style + other, SPEC["min_n"]))
        print(f"{spec['name']:22s} {null['t']:+8.2f} {pl['t']:+10.2f} {pl['slope']:+14.4f} {placebo['t']:+10.2f} "
              f"{ind2['t']:+25.2f} {ind1['t']:+15.2f}")


if __name__ == "__main__":
    main()
