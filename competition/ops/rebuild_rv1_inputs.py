"""Rebuild, on E2546's machine, the inputs remediation_v1 reads from outside its own folder (每日交易系統上線規劃 L1).

    py -3.14 -X utf8 rebuild_rv1_inputs.py links       # ROOT folders + directory junctions
    py -3.14 -X utf8 rebuild_rv1_inputs.py calendar    # #5 TWSE 115 holiday schedule (one request)
    py -3.14 -X utf8 rebuild_rv1_inputs.py universe    # #3 pit_universe.csv, #4 official_universe_2026.csv, #6 active_etfs.csv
    py -3.14 -X utf8 rebuild_rv1_inputs.py panel       # #1 panel.pkl from the TEJ export (several minutes)

remediation_v1 finds these files from its own path (RV/.. and RV/../..), so it has to run from
ROOT/examination/remediation_v1, a junction to the repo's folder: the code stays in one place, the licensed TEJ data
stays out of git. Nothing in the repo is written; existing outputs are never overwritten (delete them to rebuild).
Check the results with verify_rv1_inputs.py; a rebuilt input is only used if it passes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
ROOT = Path(r"D:\esun-agent-fund")
RV_LINK = ROOT / "examination" / "remediation_v1"
TEJ_SRC = REPO / "TZZ" / "隊友給的資料" / "tej_export"
REF = Path(__file__).resolve().parent / "ref"  # byte copies of system/config/universe.csv and joyce's mvp/config/active_etfs.csv (both now in archive/)
REPRO = ROOT / "examination" / "audit_inlcude_bloombreg" / "repro" / "factor_research"
CALENDAR = ROOT / "examination" / "audit_inlcude_bloombreg_2ndo" / "evidence" / "twse_holidaySchedule_115.json"
UNIV = ROOT / "factor_research"
ETFS = ROOT / "esun-agent-fund" / "config" / "active_etfs.csv"
CAL_URL = "https://www.twse.com.tw/holidaySchedule/holidaySchedule?response=json&queryYear=115"
TZ = dt.timezone(dt.timedelta(hours=8))


def sha(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fresh(p: Path) -> None:
    if p.exists():
        sys.exit(f"exists, not overwritten: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)


def junction(link: Path, target: Path) -> None:
    if link.exists():
        print("exists:", link)
        return
    link.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True)


def links() -> None:
    junction(RV_LINK, REPO / "remediation_v1")
    junction(ROOT / "tej_export", TEJ_SRC)  # #7: revenue_*.xlsx for factors.load_tej_revenue_yoy, price_raw_* for the panel


def calendar() -> None:
    import requests
    fresh(CALENDAR)
    r = requests.get(CAL_URL, headers={"User-Agent": "Mozilla/5.0 (research; esun TEAM_11586)"}, timeout=30)
    r.raise_for_status()
    d = r.json()
    assert d.get("stat") == "ok" and d.get("queryYear") == 2026 and d["data"], d.get("stat")
    CALENDAR.write_bytes(r.content)  # the raw response, as remediation_v1's copy was
    meta = dict(url=CAL_URL, fetched_at=dt.datetime.now(TZ).isoformat(timespec="seconds"), sha256=sha(CALENDAR), rows=len(d["data"]))
    CALENDAR.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(meta)


def universe() -> None:
    """#4 from ref/universe.csv (same 150 as remediation_v1's deployment_metadata); #3 from the handoff
    predictors, which hold exactly the point-in-time pool rows: pool of year Y = codes present Y-08-01..Y+1-07-31."""
    off = pd.read_csv(REF / "universe.csv", dtype=str, encoding="utf-8-sig")
    dm = pd.read_csv(REPO / "remediation_v1" / "outputs" / "p3" / "handoff" / "deployment_metadata.csv", dtype=str)
    assert set(off["ticker"]) == set(dm.loc[dm["in_official150"] == "True", "code"]) and len(off) == 150
    p4 = UNIV / "official_universe_2026.csv"
    fresh(p4)
    off.to_csv(p4, index=False, encoding="utf-8-sig")

    X = pd.concat(pd.read_parquet(f, columns=["date", "code"])
                  for f in sorted(glob.glob(str(REPO / "remediation_v1/outputs/p3/handoff/predictors_*.parquet"))))
    X["year"] = X["date"].dt.year.where(X["date"].dt.month >= 8, X["date"].dt.year - 1)
    pit = X[X["year"] <= 2025][["year", "code"]].drop_duplicates().sort_values(["year", "code"])
    assert (pit.groupby("year").size() == 150).all(), pit.groupby("year").size()
    p3 = UNIV / "pit_universe.csv"
    fresh(p3)
    pit.to_csv(p3, index=False, encoding="utf-8")

    fresh(ETFS)
    shutil.copyfile(REF / "active_etfs.csv", ETFS)
    for p in (p4, p3, ETFS):
        print(p, sha(p))


# ------------------------------------------------------------------ #1 panel.pkl
# Same as factor_research/01_build_panel.py (隊友給的資料/factor_research, the version we have), except that it reads
# both TEJ price exports: price_raw_* (the 150) and x_price_raw_* (the 110 other point-in-time codes).
COLS = {
    "開盤價(元)": "open", "最高價(元)": "high", "最低價(元)": "low", "收盤價(元)": "close",
    "成交量(千股)": "vol_k", "成交值(千元)": "amt_k", "報酬率％": "ret_tej",
    "週轉率％": "turnover", "流通在外股數(千股)": "shares_k", "市值(百萬元)": "mcap_m",
    "成交筆數(筆)": "trades", "本益比-TEJ": "pe", "股價淨值比-TEJ": "pb",
    "股價營收比-TEJ": "ps", "現金股利率": "dy", "次日開盤參考價": "next_ref",
    "注意股票(A)": "flag_attn", "處置股票(D)": "flag_disp", "全額交割(Y)": "flag_full",
    "漲跌停": "limit", "市場別": "market",
}


def read_xlsx(f):
    import openpyxl
    it = openpyxl.load_workbook(f, read_only=True).worksheets[0].iter_rows(values_only=True)
    hdr = next(it)
    return pd.DataFrame(list(it), columns=hdr)


def build_panel(files) -> dict:
    d = pd.concat([read_xlsx(f) for f in files], ignore_index=True)
    d["code"] = d["代號"].astype(str).str.strip()
    d["date"] = pd.to_datetime(d["年月日"])
    d = d.drop_duplicates(["code", "date"]).rename(columns=COLS)
    for c in ["open", "high", "low", "close", "vol_k", "amt_k", "ret_tej", "turnover", "shares_k",
              "mcap_m", "trades", "pe", "pb", "ps", "dy", "next_ref"]:
        d[c] = pd.to_numeric(d[c].replace("", np.nan), errors="coerce")
    for c in ["flag_attn", "flag_disp", "flag_full"]:
        d[c] = d[c].fillna("").astype(str).str.strip().ne("").astype(float)
    d = d.sort_values(["code", "date"])

    g = d.groupby("code")
    pc = g["close"].shift()
    pref = g["next_ref"].shift()
    r_px = d["close"] / pc - 1
    r_ref = d["close"] / pref.where(pref > 0) - 1
    r = d["ret_tej"] / 100
    bad = (r.abs() > 0.105) & (r_px.abs() <= 0.16) & ((r - r_px).abs() > 0.10) & pc.notna()
    fix = np.where(r_ref.notna() & (r_ref.abs() < 0.16), r_ref, r_px)
    r = r.where(~bad, fix)
    r = r.where(pc.notna(), 0.0)
    d["ret_adj"] = r
    print("fixed abnormal TEJ return events:", int(bad.sum()))

    halt = d["vol_k"].fillna(0) <= 0
    for c in ["open", "high", "low"]:
        d.loc[halt, c] = np.nan
    d["open"] = d["open"].fillna(d["close"].where(~halt))
    d["vwap"] = (d["amt_k"] / d["vol_k"]).where(~halt)
    d["vwap"] = d["vwap"].clip(lower=d["low"], upper=d["high"])

    wide = {}
    for c in ["open", "high", "low", "close", "vwap", "vol_k", "amt_k", "ret_adj", "turnover",
              "shares_k", "mcap_m", "trades", "pe", "pb", "ps", "dy", "flag_attn", "flag_disp", "flag_full"]:
        wide[c] = d.pivot(index="date", columns="code", values=c).sort_index()
    wide["halt"] = d.assign(h=halt.astype(float)).pivot(index="date", columns="code", values="h")
    wide["listed"] = wide["close"].notna()
    ret = wide["ret_adj"].fillna(0)
    tri = (1 + ret).cumprod().where(wide["listed"])
    F = tri / wide["close"]
    F = F / F.ffill().iloc[-1]
    wide["adj_factor"] = F
    for c in ["open", "high", "low", "close", "vwap"]:
        wide["a" + c] = wide[c] * F
    wide["avolume"] = wide["vol_k"] * 1000 / F
    wide["amount"] = wide["amt_k"] * 1000
    return wide


def panel() -> None:
    out = REPRO / "panel.pkl"
    fresh(out)
    files = sorted(glob.glob(str(TEJ_SRC / "price_raw_*.xlsx"))) + sorted(glob.glob(str(TEJ_SRC / "x_price_raw_*.xlsx")))
    assert len(files) == 6, files
    P = build_panel(files)
    pd.to_pickle(P, out)
    meta = dict(built_at=dt.datetime.now(TZ).isoformat(timespec="seconds"), sha256=sha(out),
                sources={Path(f).name: sha(f) for f in files}, shape=list(P["close"].shape),
                dates=[str(P["close"].index.min().date()), str(P["close"].index.max().date())],
                note="rebuilt by TZZ/系統建置/rebuild_rv1_inputs.py, not remediation_v1's original panel.pkl")
    (REPRO / "panel_rebuilt_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["links", "calendar", "universe", "panel"])
    step = ap.parse_args().step
    {"links": links, "calendar": calendar, "universe": universe, "panel": panel}[step]()
