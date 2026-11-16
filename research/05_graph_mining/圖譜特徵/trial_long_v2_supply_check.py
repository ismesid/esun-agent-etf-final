"""Coverage counts and known-answer checks for T5/T6, before they are registered. Counts non-missing cells and uses
synthetic returns only - no feature is related to a real return.

  coverage        per year: stocks per day with feature, controls and label (T5 pooled, T5 T0-only, T6)
  null world      iid noise labels/values -> slopes ~0
  planted effect  label = noise + 0.05 * z(feature) -> clearly positive, in the pooled sample and in its T0 rows
  placebo         same planted label, feature rebuilt from group-relabelled values -> loses it

    py -3.14 trial_long_v2_supply_check.py [--edges-dir integration]
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

import trial_long_v2_supply as S
from graphfeat.family import build_operator, group_permutation, select
from graphfeat.marginal import fm_slopes, summarize_slopes


def zrow(f: pd.DataFrame) -> pd.DataFrame:
    return f.sub(f.mean(axis=1), axis=0).div(f.std(axis=1), axis=0)


def operator(spec, E, grp, dates, pool, columns):
    return build_operator(select(E, **spec["edges"]), dates, pool, columns, direction=spec["direction"], weights="equal",
                          exclude=grp if spec["exclude_group"] else None)


def main() -> None:
    # coverage on the real panel (cells only)
    R, label, t0, tw_all, dates, controls, E, groups = S.prepare(synthetic=False)
    Rw = R.loc[dates]
    X = Rw.to_numpy(float)
    grp = select(E, relation="same_group")
    print(f"tradable Taiwan stocks (industry code + label): {len(tw_all)}; T0 among them: {sum(c in tw_all for c in t0)}")
    cov = {}
    for spec in S.SPEC["tests"]:
        pool = tw_all if spec["pool"] == "tw_all" else [c for c in t0 if c in tw_all]
        have = np.ones((len(dates), len(pool)), bool)
        for c in S.SPEC["controls"]:
            have &= controls[c].loc[dates, pool].notna().to_numpy()
        have &= label.reindex(index=dates, columns=pool).notna().to_numpy()
        f = operator(spec, E, grp, dates, pool, list(Rw.columns)).apply(X).notna().to_numpy() & have
        n = pd.Series(f.sum(axis=1), index=dates)
        ok = n >= max(S.SPEC["min_n"], 3 * (1 + len(S.SPEC["controls"])))
        cov[spec["name"]] = n.groupby(n.index.year).mean().round(1)
        print(f"{spec['name']:24s} edges={len(select(E, **spec['edges'])):,} days_ok={int(ok.sum())} months_ok="
              f"{int(ok.groupby(n.index.to_period('M')).any().sum())} first_ok={n[ok].index[0].date() if ok.any() else '-'}")
        if spec["pool"] == "tw_all":
            t0p = [c for c in t0 if c in pool]
            idx = [pool.index(c) for c in t0p]
            cov["T5 (T0 rows only)"] = pd.Series(f[:, idx].sum(axis=1), index=dates).groupby(dates.year).mean().round(1)
    print("\n每年平均每天可用的檔數：")
    print(pd.DataFrame(cov).to_string())

    # known-answer checks on synthetic returns
    R, label, t0, tw_all, dates, controls, E, groups = S.prepare(synthetic=True)
    Rw = R.loc[dates]
    X = Rw.to_numpy(float)
    rng = np.random.default_rng(13)
    print(f"\n{'test':24s} {'null t':>8s} {'planted t':>10s} {'planted slope':>14s} {'T0 rows t':>10s} {'placebo t':>10s}")
    for spec in S.SPEC["tests"]:
        pool = tw_all if spec["pool"] == "tw_all" else [c for c in t0 if c in tw_all]
        ctl = [controls[c].loc[dates, pool] for c in S.SPEC["controls"]]
        lab = label.reindex(index=dates, columns=pool)
        op = operator(spec, E, grp, dates, pool, list(Rw.columns))
        feat = op.apply(X)
        null = summarize_slopes(fm_slopes(lab, feat, ctl, S.SPEC["min_n"]))
        pl_lab = lab + 0.05 * zrow(feat).reindex_like(lab).fillna(0.0)
        pl = summarize_slopes(fm_slopes(pl_lab, feat, ctl, S.SPEC["min_n"]))
        t0p = [c for c in t0 if c in pool]
        t0r = summarize_slopes(fm_slopes(pl_lab[t0p], feat[t0p], [c[t0p] for c in ctl], S.SPEC["min_n"]))
        placebo = summarize_slopes(fm_slopes(pl_lab, op.apply(X[:, group_permutation(Rw.columns, groups, rng)]), ctl, S.SPEC["min_n"]))
        print(f"{spec['name']:24s} {null['t']:+8.2f} {pl['t']:+10.2f} {pl['slope']:+14.4f} {t0r['t']:+10.2f} {placebo['t']:+10.2f}")


if __name__ == "__main__":
    if "--edges-dir" in sys.argv:
        S.SPEC["edges_dir"] = sys.argv[sys.argv.index("--edges-dir") + 1]
    main()
