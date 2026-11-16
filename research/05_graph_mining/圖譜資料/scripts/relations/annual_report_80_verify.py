"""Precision check by an independent second reading (relations/README.md rule 5).

  python annual_report_80_verify.py sample   -> raw/annual_report_rel/verify/tasks.tsv + page images (png/)
  python annual_report_80_verify.py score    -> reads raw/annual_report_rel/verify/verdicts*.tsv, prints precision with
                                               Wilson 95% CI per stratum, writes relations/annual_report/verify_sample.csv
                                               (annual_report_20/60 read it and mark the sampled rows verified=spot)

The second reader (an LLM sub-agent that did not do the extraction) looks at the rendered PDF page image - not the
text layer the first pass read - and judges each claim correct / incorrect / unclear. "unclear" counts as incorrect.
Sample (fixed seed): edges.csv stratified by relation and confidence; affiliates.csv stratified by section.
"""
import csv
import math
import random
import re
import sys
from collections import defaultdict

from annual_report_common import OUTDIR, RAW, ROOT, read_csv, reports, write_csv

V = RAW / "verify"
SEED = 20261016
PLAN_EDGES = [("supplier_of", "A", 12), ("supplier_of", "B", 6), ("supplier_of", "C", 2),
              ("related_party_trade", "A", 12), ("contract", "B", 12)]
PLAN_AFF = [("shareholders", 10), ("crossholding", 10), ("affiliates", 10)]


def render(code, ry, page):
    import fitz
    fitz.TOOLS.mupdf_display_errors(False)
    out = V / "png" / f"FY{ry}_{code}_p{page}.png"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        doc = fitz.open(ROOT / reports()[(code, ry)]["local_path"])
        doc[int(page) - 1].get_pixmap(matrix=fitz.Matrix(2, 2)).save(str(out))
    return str(out)


def report_of(edge):
    """(reporter, report_year) of an edge from its source_ref filename."""
    fn = edge["source_ref"].rsplit("filename=", 1)[1]
    ry, code = fn.split("_")[0], fn.split("_")[1]
    return code, ry


def sample():
    rng = random.Random(SEED)
    edges = read_csv(OUTDIR / "edges.csv")
    s18 = read_csv(OUTDIR / "s18_rows.csv")
    tasks = []
    for rel, conf, n in PLAN_EDGES:
        pool = [e for e in edges if e["relation"] == rel and e["confidence"] == conf]
        for e in rng.sample(pool, min(n, len(pool))):
            code, ry = report_of(e)
            imgs = [render(code, ry, e["source_page"])]
            if rel == "supplier_of" and conf == "A":
                claim = (f"In the 10% customer/supplier table of {code}'s FY{ry} annual report, {e['src_raw'] if e['dst'] == code else e['dst_raw']} "
                         f"is listed (named) as a {'SUPPLIER of' if e['dst'] == code else 'CUSTOMER of'} the reporter, with share about "
                         f"{float(e['weight']):.2f}% ({e['notes'].split('；')[0 if '金額' in e['notes'].split('；')[0] else 1]}).")
            elif rel == "supplier_of":
                # coded row + the named row it was linked to
                note = e["notes"]
                rows = [r for r in s18 if r["row_id"] in set(e.get("_row_ids", "").split(";"))] or []
                code_name = e["src_raw"] if e["dst"] == code else e["dst_raw"]
                # every report page the link chain quotes: 「FY2023年報 甲公司 的 2022 欄」 -> the s18 row of that report
                refs = re.findall(r"FY(\d{4})年報 (.+?) 的 \d{4} 欄", note)
                for rref, nref in refs:
                    for r in s18:
                        if r["reporter"] == code and r["report_year"] == rref and r["name_raw"] == nref and r["page"]:
                            im = render(code, rref, r["page"])
                            if im not in imgs:
                                imgs.append(im)
                            break
                imgs = imgs[:6]
                claim = (f"Code-name link: {note.split('代號去匿名')[1][:260] if '代號去匿名' in note else note[:260]}. "
                         f"Check on the page image(s) that the two amounts are printed as stated for the stated code/name and year.")
            elif rel == "related_party_trade":
                claim = (f"In {code}'s FY{ry} related-party trade schedule: {e['src_raw']} SELLS to {e['dst_raw']} "
                         f"(amount {e['notes'].split('；')[1]}).")
            else:
                claim = (f"In {code}'s FY{ry} 重要契約 table there is a contract between the reporter and "
                         f"{e['dst_raw'] if e['src'] == code or e['src_raw'] == code else e['src_raw']}; "
                         f"provider (seller/lender/lessor/contractor/insurer) = {e['src_raw']}; {e['notes']}")
            tasks.append(dict(task_id=f"E:{e['rel_id']}", stratum=f"edges:{rel}:{conf}", claim=claim,
                              images=";".join(imgs)))
    aff = read_csv(OUTDIR / "affiliates.csv")
    for sec, n in PLAN_AFF:
        pool = [a for a in aff if a["section"] == sec]
        for i, a in enumerate(rng.sample(pool, min(n, len(pool)))):
            what = {"shareholders": f"a major shareholder of the reporter holding {a['持股比例']}%",
                    "crossholding": f"an investee in the 綜合持股比例 table, 本公司投資 {a['持股比例']}% / 綜合 {a['綜合持股比例']}%",
                    "affiliates": "a member of the reporter's 關係企業 (org chart / 各關係企業基本資料)"}[sec]
            claim = f"In {a['reporter']}'s FY{a['report_year']} annual report, page {a['page']} shows 「{a['affiliate_raw']}」 as {what}."
            tasks.append(dict(task_id=f"A:{a['reporter']}:{a['report_year']}:{sec}:{a['affiliate_raw']}", stratum=f"affiliates:{sec}",
                              claim=claim, images=render(a["reporter"], a["report_year"], a["page"])))
    write_csv(V / "tasks.tsv", tasks, ["task_id", "stratum", "claim", "images"])
    # tasks.tsv is written comma-separated by write_csv; keep a tab version for agents
    with open(V / "tasks_tab.tsv", "w", encoding="utf-8") as f:
        for t in tasks:
            f.write("\t".join([t["task_id"], t["stratum"], t["claim"].replace("\t", " "), t["images"]]) + "\n")
    print(len(tasks), "tasks ->", V / "tasks_tab.tsv")


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h


def score():
    tasks = {}
    with open(V / "tasks_tab.tsv", encoding="utf-8") as f:
        for line in f:
            t = line.rstrip("\n").split("\t")
            tasks[t[0]] = dict(task_id=t[0], stratum=t[1], claim=t[2])
    verdicts = {}
    for p in sorted(V.glob("verdicts*.tsv")):
        with open(p, encoding="utf-8") as f:
            for line in f:
                t = line.rstrip("\n").split("\t")
                if len(t) >= 2 and t[0] in tasks:
                    verdicts[t[0]] = (t[1].strip().lower(), t[2] if len(t) > 2 else "")
    rows, by = [], defaultdict(lambda: [0, 0])
    for tid, t in tasks.items():
        if tid not in verdicts:
            continue
        v, why = verdicts[tid]
        ok = v == "correct"
        group = t["stratum"].split(":")[0]
        for key in (group, t["stratum"]):
            by[key][0] += ok
            by[key][1] += 1
        rows.append(dict(task_id=tid, stratum=t["stratum"], verdict=v, reason=why, claim=t["claim"]))
    write_csv(OUTDIR / "verify_sample.csv", rows, ["task_id", "stratum", "verdict", "reason", "claim"])
    print("stratum | correct / n | precision | Wilson 95% CI")
    for key in sorted(by):
        k, n = by[key]
        p, lo, hi = wilson(k, n)
        print(f"{key} | {k} / {n} | {p:.3f} | [{lo:.3f}, {hi:.3f}]")
    print("re-run annual_report_20_affiliates.py and annual_report_60_edges.py to mark the sampled rows verified=spot")


if __name__ == "__main__":
    {"sample": sample, "score": score}[sys.argv[1]]()
