"""Independent second reading of the LLM applicant -> listed-company mappings (relations/README.md rule 5).

  python -I scripts/relations/open_data_patent_alias_verify.py sample   # draw the sample -> alias_verify_in.csv
  python -I scripts/relations/open_data_patent_alias_verify.py score    # alias_verify_out.csv -> precision + Wilson 95% CI

The sample is stratified by relation (seed fixed).  A second Sonnet sub-agent (prompt: alias_verify_prompt.md) sees
only the claim (applicant, company, relation, years), not the first reader's basis, and answers
correct / wrong / unverifiable.  Precision = correct / (correct + wrong); unverifiable rows are reported separately.
Files live in raw/open_data/patent/.
"""
import sys
from math import sqrt
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import NAME_DICT, RAW, log  # noqa: E402

PAT = RAW / "patent"
SEED = 20261016
N = 45


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def sample():
    m = pd.read_csv(PAT / "applicant_map.csv", dtype=str, keep_default_na=False)
    m = m[m["method"].str.startswith("llm")].reset_index(drop=True)
    cnt = pd.read_csv(PAT / "applicant_counts.csv", dtype=str, keep_default_na=False).drop_duplicates("applicant_zh")
    m = m.merge(cnt[["applicant_zh", "applicant_en", "country"]], on="applicant_zh", how="left")
    nd = pd.read_csv(NAME_DICT, dtype=str, keep_default_na=False)
    short = dict(zip(nd["code"], nd["name_short"]))
    m["claimed_company"] = m["node_id"].map(lambda c: short.get(c, "（舊代號或已下市）"))
    k = pd.concat([g.sample(n=min(len(g), max(1, round(N * len(g) / len(m)))), random_state=SEED)
                   for _, g in m.groupby("relation")], ignore_index=True)
    k.insert(0, "id", range(1, len(k) + 1))
    k = k.rename(columns={"node_id": "claimed_node_id"})
    k[["id", "applicant_zh", "applicant_en", "country", "claimed_node_id", "claimed_company", "relation",
       "from_year", "to_year"]].to_csv(PAT / "alias_verify_in.csv", index=False, encoding="utf-8")
    log(f"sample of {len(k)} of {len(m)} LLM rows: {k['relation'].value_counts().to_dict()}")


def score():
    v = pd.read_csv(PAT / "alias_verify_out.csv", dtype=str, keep_default_na=False)
    inp = pd.read_csv(PAT / "alias_verify_in.csv", dtype=str, keep_default_na=False)
    if set(v["id"]) != set(inp["id"]):
        raise SystemExit("verdict ids do not match the sample")
    vc = v["verdict"].value_counts().to_dict()
    c, w = vc.get("correct", 0), vc.get("wrong", 0)
    lo, hi = wilson(c, c + w)
    log(f"verdicts {vc}; precision among decided = {c}/{c + w} = {c / max(c + w, 1):.3f}, "
        f"Wilson 95% CI [{lo:.3f}, {hi:.3f}]")
    j = v.merge(inp, on="id")
    log("by relation:\n" + j.groupby(["relation", "verdict"]).size().unstack(fill_value=0).to_string())
    for r in j[j["verdict"] == "wrong"].itertuples():
        log(f"wrong: {r.applicant_zh} -> {r.claimed_node_id} {r.relation}: {r.note}")


if __name__ == "__main__":
    {"sample": sample, "score": score}[sys.argv[1] if len(sys.argv) > 1 else "score"]()
