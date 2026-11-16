"""Precision check of the supplier_of edges taken from the annual reports added in the v2 supplement (FY2018-FY2021).
Same method as annual_report_80_verify.py (independent second reader looks at the rendered page image), but only for the
new reports. The v1 sample (80_verify) covers FY2022-FY2025 and its rel_ids no longer match the rebuilt edges.csv.

  python annual_report_81_verify_new.py sample   -> raw/annual_report_rel/verify_new/tasks_n1.tsv, tasks_n2.tsv (+ page images)
  python annual_report_81_verify_new.py score    -> reads verify_new/verdicts_n*.tsv, prints precision with Wilson 95% CI,
                                                    writes relations/annual_report/verify_sample_new.csv
"""
import random
import re
import sys
from collections import defaultdict

from annual_report_80_verify import report_of, wilson
from annual_report_common import OUTDIR, RAW, ROOT, read_csv, reports, write_csv

# optional 3rd arg: comma-separated report years (default the v2 supplement FY2018-FY2021); each year set gets its own folder
YEARS = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else {"2018", "2019", "2020", "2021"}
V = RAW / ("verify_new" if YEARS == {"2018", "2019", "2020", "2021"} else f"verify_new_{min(YEARS)}_{max(YEARS)}")
SEED = 20261018
PLAN = [("A", 24), ("B", 12), ("C", 6)]


def render(code, ry, page):
    import fitz
    fitz.TOOLS.mupdf_display_errors(False)
    out = V / "png" / f"FY{ry}_{code}_p{page}.png"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        doc = fitz.open(ROOT / reports()[(code, ry)]["local_path"])
        doc[int(page) - 1].get_pixmap(matrix=fitz.Matrix(2, 2)).save(str(out))
    return str(out)


def sample():
    rng = random.Random(SEED)
    edges = [e for e in read_csv(OUTDIR / "edges.csv") if e["relation"] == "supplier_of" and report_of(e)[1] in YEARS]
    s18 = read_csv(OUTDIR / "s18_rows.csv")
    tasks = []
    for conf, n in PLAN:
        pool = [e for e in edges if e["confidence"] == conf]
        for e in rng.sample(pool, min(n, len(pool))):
            code, ry = report_of(e)
            imgs = [render(code, ry, e["source_page"])]
            if conf == "A":
                head = e["notes"].split("；")
                claim = (f"In the 10% customer/supplier table of {code}'s FY{ry} annual report, "
                         f"{e['src_raw'] if e['dst'] == code else e['dst_raw']} is listed (named) as a "
                         f"{'SUPPLIER of' if e['dst'] == code else 'CUSTOMER of'} the reporter, with share about "
                         f"{float(e['weight']):.2f}% ({head[0] if '金額' in head[0] else head[1]}).")
            else:
                note = e["notes"]
                for rref, nref in re.findall(r"FY(\d{4})年報 (.+?) 的 \d{4} 欄", note):
                    for r in s18:
                        if r["reporter"] == code and r["report_year"] == rref and r["name_raw"] == nref and r["page"]:
                            im = render(code, rref, r["page"])
                            if im not in imgs:
                                imgs.append(im)
                            break
                imgs = imgs[:6]
                claim = (f"Code-name link: {note.split('代號去匿名')[1][:260] if '代號去匿名' in note else note[:260]}. "
                         f"Check on the page image(s) that the two amounts are printed as stated for the stated code/name and year.")
            tasks.append(dict(task_id=f"E:{e['rel_id']}", stratum=f"edges:supplier_of:{conf}", claim=claim.replace("\t", " "),
                              images=";".join(imgs)))
    rng.shuffle(tasks)
    V.mkdir(parents=True, exist_ok=True)
    for k, part in enumerate((tasks[0::2], tasks[1::2]), 1):
        with open(V / f"tasks_n{k}.tsv", "w", encoding="utf-8") as f:
            for t in part:
                f.write("\t".join([t["task_id"], t["stratum"], t["claim"], t["images"]]) + "\n")
    print(len(tasks), "tasks ->", V)


def score():
    tasks = {}
    for k in (1, 2):
        for line in open(V / f"tasks_n{k}.tsv", encoding="utf-8"):
            t = line.rstrip("\n").split("\t")
            tasks[t[0]] = dict(task_id=t[0], stratum=t[1], claim=t[2])
    verdicts = {}
    for p in sorted(V.glob("verdicts_n*.tsv")):
        for line in open(p, encoding="utf-8"):
            t = line.rstrip("\n").split("\t")
            if len(t) >= 2 and t[0] in tasks:
                verdicts[t[0]] = (t[1].strip().lower(), t[2] if len(t) > 2 else "")
    rows, by = [], defaultdict(lambda: [0, 0])
    for tid, t in tasks.items():
        if tid not in verdicts:
            continue
        v, why = verdicts[tid]
        for key in ("all", t["stratum"]):
            by[key][0] += v == "correct"
            by[key][1] += 1
        rows.append(dict(task_id=tid, stratum=t["stratum"], verdict=v, reason=why, claim=t["claim"]))
    write_csv(OUTDIR / f"{V.name.replace('verify_new', 'verify_sample_new')}.csv", rows, ["task_id", "stratum", "verdict", "reason", "claim"])
    print(f"tasks {len(tasks)}, judged {len(rows)}")
    print("stratum | correct / n | precision | Wilson 95% CI")
    for key in sorted(by):
        k, n = by[key]
        p, lo, hi = wilson(k, n)
        print(f"{key} | {k} / {n} | {p:.3f} | [{lo:.3f}, {hi:.3f}]")


if __name__ == "__main__":
    {"sample": sample, "score": score}[sys.argv[1]]()
