"""Build relations/open_data/company_sector.csv: each target company's IO sectors for every table vintage.

Inputs
- raw/open_data/sector_map/llm_batch_*.csv  (node_id,name,rank,sector110,share_pct,sector52,basis,confidence)
  written by Sonnet sub-agents from the evidence pack (open_data_sector_pack.py): MOPS 主要經營業務 +
  FY2024 annual-report business section (營業比重). One to three sectors per company.
- raw/open_data/io_table/derived/concordance_110_105_100.csv (official product-level concordance; a 110
  sector is carried to the 105/100 sector holding most of its products)
Vintages: IO2021 = 110年 163 部門 (direct), IO2016 = 105年 164 部門 and IO2011 = 100年 166 部門
(via concordance), IO2006 = 95年 52 部門 (the 52-sector code chosen by the LLM).

Review overrides: relations/open_data/manual_sector_overrides.csv replaces the LLM rows of a company for the
listed vintages (e.g. 台新新光金 before the 2025 merger with 新光金); such rows get
extracted_by = "llm:claude-opus-5-5（審閱修正）".
Note: otherwise the mapping uses each company's CURRENT business (FY2024 evidence) for all vintages.
Usage:  python -I scripts/relations/open_data_company_sector.py
"""
import glob
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import OUT, RAW, log, target_companies  # noqa: E402

SM = RAW / "sector_map"
DER = RAW / "io_table" / "derived"
LLM = "llm:claude-sonnet-5-5"
REVIEW = "llm:claude-opus-5-5（審閱修正）"
FIELDS = ["node_id", "name", "graph_tier", "io_vintage", "sector_rank", "sector", "share_pct",
          "sector_110", "mapping", "basis", "evidence", "extracted_by", "confidence", "verified", "notes"]


def load_llm():
    parts = []
    for f in sorted(glob.glob(str(SM / "llm_batch_*.csv"))):
        d = pd.read_csv(f, dtype=str, keep_default_na=False)
        d["batch_file"] = Path(f).name
        parts.append(d)
    df = pd.concat(parts, ignore_index=True)
    df["node_id"] = df["node_id"].str.strip()
    df["rank"] = df["rank"].astype(int)
    df["share_pct"] = pd.to_numeric(df["share_pct"], errors="coerce").fillna(0).clip(0, 100)
    return df


def validate(df):
    s110 = set((SM / "sectors_110_163.txt").read_text(encoding="utf-8").split())
    s52 = set((SM / "sectors_095_52.txt").read_text(encoding="utf-8").split())
    bad = df[~df["sector110"].isin(s110) | ~df["sector52"].isin(s52)]
    if len(bad):
        raise SystemExit(f"unknown sector strings:\n{bad[['node_id', 'sector110', 'sector52']]}")
    want = {r["node_id"] for r in target_companies()}
    missing = sorted(want - set(df["node_id"]))
    if missing:
        raise SystemExit(f"companies without a sector mapping: {missing}")
    extra = sorted(set(df["node_id"]) - want)
    if extra:
        log(f"ignoring rows for non-target codes: {extra}")
    return df[df["node_id"].isin(want)]


def rows_for(df, ov, code, vint):
    """LLM rows of a company, or the review override for this vintage if there is one."""
    o = ov[(ov["node_id"] == code) & ov["io_vintages"].map(lambda v: v == "all" or vint in v.split(";"))]
    if len(o):
        o = o.assign(name=df.loc[df["node_id"] == code, "name"].iloc[0], extracted_by=REVIEW)
        return o
    return df[df["node_id"] == code].assign(extracted_by=LLM)


def main():
    df = validate(load_llm())
    ov = pd.read_csv(OUT / "manual_sector_overrides.csv", dtype=str, keep_default_na=False)
    ov["rank"] = ov["rank"].astype(int)
    ov["share_pct"] = pd.to_numeric(ov["share_pct"])
    conc = pd.read_csv(DER / "concordance_110_105_100.csv")
    to105 = conc.sort_values("n_products").groupby("s110")["s105"].last().to_dict()
    to100 = conc.sort_values("n_products").groupby("s110")["s100"].last().to_dict()
    tier = {r["node_id"]: r["graph_tier"] for r in target_companies()}
    pack = pd.read_csv(SM / "pack" / "companies.csv", dtype=str, keep_default_na=False).set_index("node_id")
    rows = []
    for (code, name), _ in df.groupby(["node_id", "name"], sort=True):
        ev = f"MOPS t05st03 主要經營業務；年報業務內容 {pack.at[code, 'text_fy'] or '無'}（text_peer 抽取）"
        for vint, col, mapping in (("IO2021", "sector110", "direct"), ("IO2016", "s105", "concordance"),
                                   ("IO2011", "s100", "concordance"), ("IO2006", "sector52", "direct_52")):
            g = rows_for(df, ov, code, vint).sort_values("rank")
            acc = {}
            for r in g.itertuples():
                sec = {"sector110": r.sector110, "sector52": r.sector52,
                       "s105": to105.get(r.sector110, ""), "s100": to100.get(r.sector110, "")}[col]
                if not sec:
                    continue
                a = acc.setdefault(sec, {"share": 0.0, "ranks": [], "s110": [], "basis": [], "conf": [],
                                         "by": r.extracted_by})
                a["share"] += float(r.share_pct)
                a["ranks"].append(r.rank)
                a["s110"].append(r.sector110)
                a["basis"].append(r.basis)
                a["conf"].append(r.confidence)
            for i, (sec, a) in enumerate(sorted(acc.items(), key=lambda kv: min(kv[1]["ranks"]))):
                rows.append({"node_id": code, "name": name, "graph_tier": tier.get(code, ""),
                             "io_vintage": vint, "sector_rank": i + 1, "sector": sec,
                             "share_pct": int(round(min(a["share"], 100))),
                             "sector_110": ";".join(dict.fromkeys(a["s110"])), "mapping": mapping,
                             "basis": "；".join(dict.fromkeys(a["basis"])), "evidence": ev,
                             "extracted_by": a["by"], "confidence": min(a["conf"], key=["high", "medium", "low"].index)
                             if all(c in ("high", "medium", "low") for c in a["conf"]) else a["conf"][0],
                             "verified": "none",
                             "notes": "" if len(a["ranks"]) == 1 else "多個 110 部門併入同一部門，比重相加"})
    out = pd.DataFrame(rows, columns=FIELDS)
    OUT.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT / "company_sector.csv", index=False, encoding="utf-8")
    log(f"company_sector.csv: {len(out)} rows, {out['node_id'].nunique()} companies")


if __name__ == "__main__":
    main()
