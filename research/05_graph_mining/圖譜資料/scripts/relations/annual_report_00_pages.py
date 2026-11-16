"""Cache the text of every page of the local annual-report PDFs (no downloads).

Input : raw/annual_reports/FY20xx/manifest.csv + the PDFs it names.
Output: raw/annual_report_rel/pages/FY20xx/<code>.json.gz  (list of page texts, page 1 = index 0)
        raw/annual_report_rel/reports.csv  (one row per PDF: code, fy, report_year, filename,
        announce_date, url, n_pages, sha256)

Re-runnable: a cached page file is reused unless --refresh.
Run: python -u annual_report_00_pages.py [--refresh]
"""
import csv
import gzip
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # TZZ/圖譜資料
AR = ROOT / "raw" / "annual_reports"
OUT = ROOT / "raw" / "annual_report_rel"
URL = "https://doc.twse.com.tw/server-java/t57sb01?step=9&kind=F&co_id={code}&filename={fn}"


def extract(job):
    pdf, dst = job
    import fitz
    fitz.TOOLS.mupdf_display_errors(False)
    doc = fitz.open(pdf)
    pages = [p.get_text() for p in doc]
    with gzip.open(dst, "wt", encoding="utf-8") as f:
        json.dump(pages, f, ensure_ascii=False)
    return dst, len(pages)


def main():
    refresh = "--refresh" in sys.argv
    rows, jobs = [], []
    for fy_dir in sorted(AR.glob("FY20*")):
        fy = fy_dir.name
        (OUT / "pages" / fy).mkdir(parents=True, exist_ok=True)
        for r in csv.DictReader(open(fy_dir / "manifest.csv", encoding="utf-8-sig", newline="")):
            fn = r["filename"]
            if not fn or not (fy_dir / fn).exists():
                continue
            dst = OUT / "pages" / fy / f"{r['code']}.json.gz"
            # filename on disk is "<code>_<doc.twse filename>"
            twse_fn = fn.split("_", 1)[1] if fn.startswith(r["code"] + "_") else fn
            rows.append(dict(code=r["code"], fy=fy, report_year=fy[2:], filename=fn,
                             announce_date=r["announce_date"], upload_raw=r["upload_raw"],
                             url=URL.format(code=r["code"], fn=twse_fn), sha256=r["sha256"],
                             local_path=f"raw/annual_reports/{fy}/{fn}", n_pages=""))
            if refresh or not dst.exists():
                jobs.append((str(fy_dir / fn), str(dst)))
    print(f"{len(rows)} reports, {len(jobs)} to extract", flush=True)
    with ProcessPoolExecutor(max_workers=6) as ex:
        for i, (dst, n) in enumerate(ex.map(extract, jobs, chunksize=2), 1):
            if i % 25 == 0:
                print(f"  {i}/{len(jobs)}", flush=True)
    for r in rows:
        with gzip.open(OUT / "pages" / r["fy"] / f"{r['code']}.json.gz", "rt", encoding="utf-8") as f:
            r["n_pages"] = len(json.load(f))
    with open(OUT / "reports.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT / 'reports.csv'}")


if __name__ == "__main__":
    main()
