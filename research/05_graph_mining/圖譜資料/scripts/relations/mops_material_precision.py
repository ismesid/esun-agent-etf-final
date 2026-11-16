"""Precision check for relations/mops_material/edges.csv by an independent second reading.

  python mops_material_precision.py sample [--n 60] [--seed 20261016]
      -> raw/mops_material/precision/sample_1.jsonl, sample_2.jsonl (row + trimmed announcement text) for the
         second readers; n/3 rows from each stratum: llm, rule_form (standard asset/loan/guarantee form read by
         regex), subject_only (counterparty parsed from the subject because the body was not fetched or not sent
         to the LLM)
  python mops_material_precision.py score
      -> reads raw/mops_material/precision/judged_*.jsonl, prints precision and Wilson 95% CI per stratum,
         writes relations/mops_material/precision.csv and marks the sampled rows verified=spot in edges.csv

The second reader (a separate Sonnet sub-agents that never saw the extraction output format or prompt)
judges each sampled `contract` row against the announcement text only.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mops_material_common import OUT, RAW  # noqa: E402
from mops_material_extract import trim  # noqa: E402

PREC = RAW / "precision"

JUDGE_PROMPT = """你是查核員。輸入檔每行是一筆從台灣上市櫃公司重大訊息抽出的「關係列」與該公告原文（text）。
請只根據原文判斷這一列是否正確，每行輸出一行 JSON：
{"rel_id": "...", "counterparty_ok": true/false, "direction_ok": true/false, "group_flag_ok": true/false,
 "amount_ok": true/false/null, "verdict": "correct" 或 "incorrect", "reason": "20 字內"}
判準：
- counterparty_ok：counterparty 名稱確實出現在原文，且確實是這筆交易／合作／借貸／背書的對方（不是主管機關、會計師、標的物名稱、發布公司自己）。
- direction_ok：role 描述的方向符合原文（例：seller＝對方賣給發布公司；buyer＝對方向發布公司買；borrower＝發布公司借錢給對方；guaranteed＝發布公司為對方背書保證；partner＝合作夥伴；investee＝被取得／處分股權的公司）。
- group_flag_ok：intra_group（Y＝集團內子公司／母公司等，N＝非關係人，?＝原文未載明）與原文一致；原文沒寫而填 ? 算對。
- amount_ok：amount 與原文交易總金額一致（容許單位換算；原文無金額而 amount 為空算 null）。
- verdict：counterparty_ok 與 direction_ok 都為 true 才是 correct（group_flag 與 amount 另計，不影響 verdict）。
"""


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return c - h, c + h


def stratum(r) -> str:
    if r.extracted_by.startswith("llm"):
        return "llm"
    return "subject_only" if "from_subject_only" in r.notes else "rule_form"


def sample(n: int, seed: int) -> None:
    e = pd.read_csv(OUT / "edges.csv", dtype=str, keep_default_na=False)
    e = e[e.relation == "contract"].copy()
    e["stratum"] = [stratum(r) for r in e.itertuples()]
    det = {}
    with open(RAW / "details.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            det[d["id"]] = d
    s = pd.concat([g.sample(min(len(g), n // 3), random_state=seed) for _, g in e.groupby("stratum")])
    s = s.sample(frac=1, random_state=seed)                      # mix strata so each reader sees all of them
    PREC.mkdir(parents=True, exist_ok=True)
    recs = []
    for r in s.itertuples():
        q = dict(x.split("=", 1) for x in r.notes.split(";") if "=" in x)
        ident = r.source_ref.split("companyId=")[1]
        cid = ident.split("&")[0]
        ed = ident.split("enterDate=")[1].split("&")[0]
        sn = ident.split("serialNumber=")[1]
        d = det.get(f"{cid}_{ed}_{sn}")
        company_side = r.src_raw if q.get("role") in ("buyer", "borrower", "guaranteed", "licensee",
                                                       "investee") else r.dst_raw
        cp = r.dst_raw if company_side == r.src_raw else r.src_raw
        recs.append(dict(rel_id=r.rel_id, company=f"{cid} {r.source_page.split(' ')[0] if d is None else d['company_name']}",
                         subject=q.get("主旨", "") if d is None else d["subject"], counterparty=cp,
                         role=q.get("role", ""), intra_group=q.get("intra_group", ""), amount=q.get("金額", ""),
                         text_source="body" if d else "subject_only (body not fetched; judge from the subject)",
                         text=trim(d["text"], 3000) if d else r.snippet))
    half = (len(recs) + 1) // 2
    for k, part in ((1, recs[:half]), (2, recs[half:])):
        with open(PREC / f"sample_{k}.jsonl", "w", encoding="utf-8") as f:
            for x in part:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
    (PREC / "JUDGE_PROMPT.txt").write_text(JUDGE_PROMPT, encoding="utf-8")
    print(f"sampled {len(recs)} rows -> {PREC}/sample_1.jsonl, sample_2.jsonl")
    print(s.stratum.value_counts().to_string())


def score() -> None:
    js = [json.loads(x) for f in sorted(PREC.glob("judged_*.jsonl"))
          for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    j = pd.DataFrame(js).drop_duplicates("rel_id")
    e = pd.read_csv(OUT / "edges.csv", dtype=str, keep_default_na=False)
    e["stratum"] = [stratum(r) for r in e.itertuples()]
    j = j.merge(e[["rel_id", "stratum"]], on="rel_id", how="left")
    pop = e[e.relation == "contract"].stratum.value_counts()
    rows = []
    for name, g in [("all_pooled", j)] + list(j.groupby("stratum")):
        k = int((g.verdict == "correct").sum())
        lo, hi = wilson(k, len(g))
        rows.append(dict(subset=name, n=len(g), correct=k, precision=round(k / len(g), 3) if len(g) else None,
                         wilson_lo=round(lo, 3), wilson_hi=round(hi, 3),
                         group_flag_ok=round(g.group_flag_ok.astype(bool).mean(), 3),
                         amount_ok=round(g.amount_ok.dropna().astype(bool).mean(), 3) if g.amount_ok.notna().any() else None,
                         population_rows=int(pop.get(name, len(e[e.relation == "contract"]))) if name != "all_pooled" else int(pop.sum())))
    out = pd.DataFrame(rows)
    st = out[out.subset != "all_pooled"]
    w = st.population_rows / st.population_rows.sum()
    out.loc[out.subset == "all_pooled", "weighted_precision"] = round(float((st.precision * w).sum()), 3)
    out.to_csv(OUT / "precision.csv", index=False, encoding="utf-8")
    print(out.to_string(index=False))
    e = e.drop(columns="stratum")
    e.loc[e.rel_id.isin(set(j.rel_id)), "verified"] = "spot"
    e.to_csv(OUT / "edges.csv", index=False, encoding="utf-8")
    bad = j[j.verdict != "correct"]
    if len(bad):
        print(bad[["rel_id", "stratum", "reason"]].to_string(index=False))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["sample", "score"])
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=20261016)
    a = ap.parse_args()
    sample(a.n, a.seed) if a.cmd == "sample" else score()


if __name__ == "__main__":
    main()
