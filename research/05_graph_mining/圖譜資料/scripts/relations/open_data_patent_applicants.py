"""Map TIPO patent applicants to Taiwan listed companies.

Step 1 (rule): exact match of the normalised Chinese applicant name to the legal name of any
TWSE/TPEx company (ref/name_dict.csv name_full) or to the MOPS legal / former name of a target company
(raw/open_data/mops_profile/*.json: companyName, beforeChangeName).  Normalisation: 臺->台, drop
spaces, full-width brackets -> half-width.
Step 2 (LLM, reviewed): corporate applicants with >= MIN_PAT patents from TW (and CN/HK/SG/KY/VG/BM/MO,
where Taiwanese groups register subsidiaries) that are NOT matched in step 1 are written to
raw/open_data/patent/applicants_unmatched_top.csv; Sonnet sub-agents decide which of them are former names,
merged predecessors or subsidiaries of a listed company and from which year.  Pass 1 (460 names, found
while the 2008-2015 patents were downloaded) = alias_pass1_input.csv -> applicant_alias_llm.csv; pass 2 = all
the other names, split into alias_pass2_in_1..6.csv (written once, never reshuffled) -> alias_pass2_out_1..6.csv
(prompt: alias_pass2_prompt.md).  Format of the LLM files: applicant_zh,node_id,relation,from_year,to_year,basis;
relation = former_name / self_delisted (old code of a delisted company) / merged_into / subsidiary.
Valid node_id: a code in ref/name_dict.csv or a 4-digit stock code with a market cap in
raw/nodedata/market/market_cap_monthly.parquet (listed in alias_ref_codes.csv, which this script writes).
Output: raw/open_data/patent/applicant_map.csv  applicant_zh, node_id, method, relation, from_year, to_year,
        n_patents, basis
Usage:  python -I scripts/relations/open_data_patent_applicants.py
"""
import glob
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import NAME_DICT, RAW, ROOT, log, target_companies  # noqa: E402

PAT = RAW / "patent"
COMPACT = PAT / "tipo" / "compact"
MIN_PAT = 10          # names with fewer patents in total can never reach 10 in a 5-year window
N_BATCHES = 6


def norm(s):
    s = (s or "").replace("臺", "台").replace("（", "(").replace("）", ")")
    return re.sub(r"\s+", "", s)


def applicant_counts():
    cnt, first, last = Counter(), {}, {}
    en = {}
    for f in sorted(glob.glob(str(COMPACT / "*.csv.gz"))):
        d = pd.read_csv(f, dtype=str, keep_default_na=False, usecols=["publish_date", "applicants"])
        y = int(Path(f).name[:4])
        for apps in d["applicants"]:
            seen = set()
            for a in apps.split("|"):
                parts = a.split("::")
                zh = norm(parts[0])
                if not zh or zh in seen:
                    continue
                seen.add(zh)
                cnt[zh] += 1
                first[zh] = min(first.get(zh, y), y)
                last[zh] = max(last.get(zh, y), y)
                if len(parts) > 2:
                    en.setdefault(zh, (parts[1], parts[2]))
    rows = [{"applicant_zh": k, "applicant_en": en.get(k, ("", ""))[0], "country": en.get(k, ("", ""))[1],
             "n_patents": v, "first_year": first[k], "last_year": last[k]} for k, v in cnt.items()]
    return pd.DataFrame(rows).sort_values("n_patents", ascending=False)


def exact_names():
    names = {}
    nd = pd.read_csv(NAME_DICT, dtype=str, keep_default_na=False)
    for r in nd.itertuples():
        if r.name_full:
            names[norm(html.unescape(r.name_full))] = (r.code, "name_dict")  # 2 rows hold HTML entities
    for r in target_companies():
        p = RAW / "mops_profile" / f"{r['node_id']}.json"
        if not p.exists():
            continue
        res = json.loads(p.read_text(encoding="utf-8"))["payload"]["result"]
        for key, how in (("companyName", "mops_name"), ("beforeChangeName", "mops_former_name")):
            v = norm(res.get(key, {}).get("value", ""))
            for nm in re.split(r"[、,;；]", v):
                if nm.endswith("公司"):
                    names.setdefault(nm, (r["node_id"], how))
    return names


def stock_code_reference():
    """4-digit stock codes that ever had a market cap (incl. delisted ones) with first / last month."""
    mc = pd.read_parquet(ROOT / "raw" / "nodedata" / "market" / "market_cap_monthly.parquet")
    short = dict(pd.read_csv(NAME_DICT, dtype=str, keep_default_na=False)[["code", "name_short"]].values)
    rows = []
    for c in mc.columns:
        if re.fullmatch(r"[1-9]\d{3}", c):
            s = mc[c].dropna()
            if len(s):
                rows.append({"code": c, "name_short_if_current": short.get(c, ""),
                             "first_month": s.index.min().strftime("%Y-%m"),
                             "last_month": s.index.max().strftime("%Y-%m")})
    ref = pd.DataFrame(rows)
    ref.to_csv(PAT / "alias_ref_codes.csv", index=False, encoding="utf-8")
    return ref


def write_pass2_batches(un):
    """Split the names not seen in pass 1 into N_BATCHES round-robin batches (by patent count) for the LLM;
    written once so that finished batches never change."""
    if (PAT / "alias_pass2_in_1.csv").exists():
        return
    p1 = pd.read_csv(PAT / "alias_pass1_input.csv", dtype=str, keep_default_na=False)
    new = un[~un["applicant_zh"].isin(p1["applicant_zh"])].reset_index(drop=True)
    for k in range(N_BATCHES):
        new.iloc[k::N_BATCHES].to_csv(PAT / f"alias_pass2_in_{k + 1}.csv", index=False, encoding="utf-8")
    log(f"pass-2 batches written: {len(new)} names in {N_BATCHES} files")


def main():
    counts = applicant_counts()
    counts.to_csv(PAT / "applicant_counts.csv", index=False, encoding="utf-8")
    names = exact_names()
    rows = []
    for r in counts.itertuples():
        if r.applicant_zh in names:
            code, how = names[r.applicant_zh]
            rows.append({"applicant_zh": r.applicant_zh, "node_id": code, "method": "exact",
                         "relation": "self" if how != "mops_former_name" else "former_name",
                         "from_year": "", "to_year": "", "n_patents": r.n_patents, "basis": how})
    matched = {r["applicant_zh"] for r in rows}
    # TW applicants plus places where Taiwanese groups register subsidiaries (e.g. 鴻富錦精密工業(深圳))
    un = counts[counts["country"].isin(["TW", "CN", "HK", "SG", "KY", "VG", "BM", "MO"])
                & ~counts["applicant_zh"].isin(matched)
                & counts["applicant_zh"].str.contains("公司") & ~counts["applicant_zh"].str.contains(
                    "大學|學院|研究院|基金會|財團法人|社團法人|行政法人|醫院")]
    un = un[un["n_patents"] >= MIN_PAT]
    un.to_csv(PAT / "applicants_unmatched_top.csv", index=False, encoding="utf-8")
    ref = stock_code_reference()
    write_pass2_batches(un)
    files = sorted(glob.glob(str(PAT / "applicant_alias_llm*.csv")) + glob.glob(str(PAT / "alias_pass2_out_*.csv")))
    if files:
        cols = ["applicant_zh", "node_id", "relation", "from_year", "to_year", "basis"]
        a = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False, usecols=cols) for f in files],
                      ignore_index=True)
        a["applicant_zh"] = a["applicant_zh"].map(norm)
        a["relation"] = a["relation"].str.strip()
        a = a.drop_duplicates(["applicant_zh", "node_id", "relation", "from_year", "to_year"])
        # a code is valid if it is a current company in name_dict or a 4-digit stock code that ever had a price
        valid = set(pd.read_csv(NAME_DICT, dtype=str, keep_default_na=False)["code"]) | set(ref["code"])
        ok = a["node_id"].isin(valid) & a["relation"].isin(["former_name", "self_delisted", "merged_into", "subsidiary"])
        if (~ok).sum():
            log(f"alias rows with unknown code or relation dropped: {int((~ok).sum())}")
        a = a[ok & ~a["applicant_zh"].isin(matched)]
        n = counts.set_index("applicant_zh")["n_patents"]
        for r in a.itertuples():
            rows.append({"applicant_zh": r.applicant_zh, "node_id": r.node_id, "method": "llm:claude-sonnet-5-5",
                         "relation": r.relation, "from_year": r.from_year, "to_year": r.to_year,
                         "n_patents": int(n.get(r.applicant_zh, 0)), "basis": r.basis})
    else:
        log("no LLM alias files yet: only exact matches")
    out = pd.DataFrame(rows)
    out.to_csv(PAT / "applicant_map.csv", index=False, encoding="utf-8")
    log(f"applicants: {len(counts)} distinct; mapped {len(out)} names to {out['node_id'].nunique()} companies; "
        f"unmatched top TW list {len(un)}")


if __name__ == "__main__":
    main()
