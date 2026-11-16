"""Check the rebuilt remediation_v1 inputs (rebuild_rv1_inputs.py) against what guaisme's machine produced.

    py -3.14 -X utf8 verify_rv1_inputs.py

The reference files are remediation_v1's own outputs, which came from his original inputs: outputs/p1_trading_calendar.csv
(from his holiday file), outputs/p3/handoff/predictors_*.parquet and labels.parquet (from his panel), deployment_metadata.csv.
A rebuilt input that disagrees is not used. The last gate is wf_graph.py --check-only (W1: F4's 48 seasons to 1e-9).
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from rebuild_rv1_inputs import CALENDAR, ETFS, REPO, REPRO, UNIV

RV = REPO / "remediation_v1"
H = RV / "outputs" / "p3" / "handoff"
TOL = 1e-6
results = []


def check(name: str, ok: bool, detail) -> None:
    results.append(dict(check=name, ok=bool(ok), detail=detail))
    print(("PASS " if ok else "FAIL ") + name + " | " + str(detail), flush=True)


def calendar() -> None:
    d = json.load(open(CALENDAR, encoding="utf-8"))
    hol = {r[0] for r in d["data"] if "開始交易" not in r[1] and "最後交易" not in r[1]}  # daily.trading_days' rule
    ref = pd.read_csv(RV / "outputs" / "p1_trading_calendar.csv", encoding="utf-8-sig")
    ours = [pd.Timestamp(s).weekday() < 5 and s not in hol for s in ref["date"]]
    check("calendar = p1_trading_calendar (10/21-11/30)", list(ref["twse_trading"]) == ours, f"{len(ref)} days")
    days = pd.bdate_range("2026-10-27", "2026-11-27")
    n = sum(d.strftime("%Y-%m-%d") not in hol for d in days)
    check("contest has 24 trading days, 10/26 closed", n == 24 and "2026-10-26" in hol, f"{n} days")


def universe() -> None:
    off = set(pd.read_csv(UNIV / "official_universe_2026.csv", dtype=str, encoding="utf-8-sig")["ticker"])
    dm = pd.read_csv(H / "deployment_metadata.csv", dtype=str)
    check("official 150 = deployment_metadata", off == set(dm.loc[dm["in_official150"] == "True", "code"]), len(off))
    pit = pd.read_csv(UNIV / "pit_universe.csv", dtype={"code": str})
    sizes = pit.groupby("year").size().to_dict()
    check("pit pool: 150 codes in every year 2018-2025", sorted(sizes) == list(range(2018, 2026)) and set(sizes.values()) == {150}, sizes)
    check("pit pool within the 260 TEJ codes", set(pit["code"]) <= set(dm["code"]), len(set(pit["code"])))
    etf = set(pd.read_csv(ETFS, dtype=str)["ticker"])
    snaps = sorted(glob.glob(str(RV / "data_live" / "etf" / "*" / "snapshot.csv")))
    seen = set(pd.read_csv(snaps[-1], dtype=str)["etf"]) if snaps else set()
    check("active_etfs.csv = ETFs in the latest snapshot", len(etf) == 30 and (not seen or etf == seen),
          f"{len(etf)} listed, snapshot {Path(snaps[-1]).parent.name if snaps else None} has {len(seen)}")


def cntd60(ret: pd.DataFrame) -> pd.DataFrame:
    """CNTD60 as src/live/factors defines it: share of up days minus share of down days over 60 returns."""
    up = (ret > 1e-9).astype(float).where(ret.notna())
    dn = (ret < -1e-9).astype(float).where(ret.notna())
    n = up.rolling(60).count()
    return (up.rolling(60, min_periods=60).mean() - dn.rolling(60, min_periods=60).mean()).where(n == 60)


def compare(name: str, ours: pd.DataFrame, ref: pd.DataFrame, col: str, f32: bool) -> None:
    """ref: long (date, code, col). Share of reference cells we reproduce within TOL (after float32 rounding if f32)."""
    o = ours.stack(future_stack=True).rename("ours").reset_index()
    o.columns = ["date", "code", "ours"]
    m = ref[["date", "code", col]].merge(o, on=["date", "code"], how="left")
    a, b = m[col].to_numpy(float), m["ours"].to_numpy(float)
    if f32:
        b = b.astype(np.float32).astype(float)
    both = np.isfinite(a) & np.isfinite(b)
    same_nan = (~np.isfinite(a)) & (~np.isfinite(b))
    diff = np.abs(a - b)
    match = (both & (diff <= TOL * np.maximum(1, np.abs(a)))) | same_nan
    worst = m.loc[both].assign(d=diff[both]).nlargest(3, "d")[["date", "code", col, "ours"]].to_dict("records")
    check(name, match.mean() >= 0.9999, dict(cells=len(m), match=round(float(match.mean()), 6),
                                             ref_only=int((np.isfinite(a) & ~np.isfinite(b)).sum()),
                                             ours_only=int((~np.isfinite(a) & np.isfinite(b)).sum()),
                                             max_abs_diff=float(diff[both].max()) if both.any() else None, worst=worst))


def panel() -> None:
    P = pd.read_pickle(REPRO / "panel.pkl")
    need = ["close", "vwap", "halt", "listed", "mcap_m", "ret_adj", "dy", "vol_k"]
    check("panel has the 8 fields remediation_v1 reads", all(k in P for k in need), [k for k in need if k not in P])
    idx = P["close"].index
    check("panel ends on TEJ_END 2026-10-14", idx.max() == pd.Timestamp("2026-10-14"), f"{idx.min().date()}..{idx.max().date()}, {P['close'].shape}")
    W = pd.read_pickle(RV / "outputs" / "p2_market_extra.pkl")  # guaisme's file, built from his panel
    k = next(iter(W))
    check("dates and codes = p2_market_extra.pkl", W[k].index.equals(idx) and set(W[k].columns) == set(P["close"].columns),
          f"p2 {W[k].shape} vs panel {P['close'].shape}")
    X = pd.concat(pd.read_parquet(f, columns=["date", "code", "DY", "CNTD60"]) for f in sorted(glob.glob(str(H / "predictors_*.parquet"))))
    compare("DY = predictors", P["dy"], X, "DY", f32=True)
    compare("CNTD60 from ret_adj = predictors", cntd60(P["ret_adj"]), X, "CNTD60", f32=True)
    L = pd.read_parquet(H / "labels.parquet")
    av = P["avwap"]
    for h in (1, 5):
        lab = av.shift(-(1 + h)) / av.shift(-1) - 1      # fwd_h(d) = adjVWAP[d+1+h] / adjVWAP[d+1] - 1
        compare(f"label h={h} from vwap, ret_adj = labels.parquet", lab, L[L["horizon"] == h], "label", f32=False)


if __name__ == "__main__":
    calendar()
    universe()
    panel()
    out = REPRO / "verify_rv1_inputs.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    bad = [r["check"] for r in results if not r["ok"]]
    print("ALL PASS" if not bad else f"FAILED: {bad}")
    sys.exit(1 if bad else 0)
