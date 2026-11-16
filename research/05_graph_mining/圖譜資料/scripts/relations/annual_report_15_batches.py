"""Concatenate packets of one section into batch files for the LLM extraction step.

Usage: python annual_report_15_batches.py <section> <packets_per_batch> [--only FY2023_2330,FY2023_3008] [--prefix pilot]
Output: raw/annual_report_rel/batches/<section>/<prefix>_NN.txt  and  <prefix>_manifest.csv (batch, packet)
Packets already listed in an existing *_manifest.csv of that section are skipped (no double work), unless --redo
(used after an interrupted run: re-batch exactly the packets whose output is missing).
"""
import argparse
import csv

from annual_report_common import RAW


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("section")
    ap.add_argument("per_batch", type=int)
    ap.add_argument("--only", default="")
    ap.add_argument("--prefix", default="batch")
    ap.add_argument("--redo", action="store_true", help="re-batch --only packets even if an earlier manifest lists them")
    a = ap.parse_args()
    src = RAW / "packets" / a.section
    out = RAW / "batches" / a.section
    out.mkdir(parents=True, exist_ok=True)
    done = set()
    for m in out.glob("*_manifest.csv"):
        done |= {r["packet"] for r in csv.DictReader(open(m, encoding="utf-8"))}
    names = sorted(p.stem for p in src.glob("*.txt"))
    if a.only:
        names = [n for n in names if n in set(a.only.split(","))]
    if not a.redo:
        names = [n for n in names if n not in done]
    rows = []
    for b in range(0, len(names), a.per_batch):
        chunk = names[b:b + a.per_batch]
        bname = f"{a.prefix}_{b // a.per_batch + 1:02d}"
        with open(out / f"{bname}.txt", "w", encoding="utf-8") as f:
            for n in chunk:
                f.write((src / f"{n}.txt").read_text(encoding="utf-8").rstrip() + "\n\n")
                rows.append(dict(batch=bname, packet=n))
    with open(out / f"{a.prefix}_manifest.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["batch", "packet"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(names)} packets -> {len({r['batch'] for r in rows})} batches in {out}")


if __name__ == "__main__":
    main()
