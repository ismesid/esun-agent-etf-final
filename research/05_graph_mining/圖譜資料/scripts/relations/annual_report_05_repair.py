"""Repair the broken text layers in the cached annual-report pages (run after 00_pages, before 10_locate).

Many PDFs (南亞 FY2022, 元大金, 力旺, 合晶, 欣銓 ...) embed ETen-B5 / DFKai fonts without a ToUnicode map, so
PyMuPDF returns glyph ids instead of characters; the text looks like 「ᔈճ\\u0a7b\\u0b11ᗉ」 and no keyword search
finds anything (those reports silently produced no packets before this step). The text_peer layer already solved this:
glyph id = 499 + position in Big5 order, see text_peer_extract.repair_page. This script applies that decoder to every
page of every cached report that needs it and rewrites the page cache in place.

Input : raw/annual_report_rel/pages/FY20xx/<code>.json.gz  (from 00_pages) + the PDFs
Output: the same cache files with repaired page text (the pre-repair file is copied once to pages_orig/),
        raw/annual_report_rel/repair_log.csv (code, report_year, pages, repaired, still_garbled)
A page is replaced only when the decoder changed something and the share of common Chinese characters did not drop.
Re-runnable: pages_orig/ is the source when it exists, so a second run gives the same result.
Run: python -u annual_report_05_repair.py
"""
import gzip
import json
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from annual_report_common import RAW, ROOT, reports, write_csv  # noqa: E402


def repair_one(job):
    code, ry, local_path = job
    import fitz
    import text_peer_extract as tp
    from annual_report_10_locate import garbled
    fitz.TOOLS.mupdf_display_errors(False)
    cache = RAW / "pages" / f"FY{ry}" / f"{code}.json.gz"
    orig = RAW / "pages_orig" / f"FY{ry}" / f"{code}.json.gz"
    src = orig if orig.exists() else cache
    with gzip.open(src, "rt", encoding="utf-8") as f:
        pg = json.load(f)
    todo = [i for i, t in enumerate(pg) if tp.needs_repair(tp.norm(t))]
    if not todo:
        return dict(code=code, report_year=ry, pages=len(pg), repaired=0, still_garbled=sum(garbled(t) for t in pg))
    doc = fitz.open(ROOT / local_path)
    n_fix = 0
    for i in todo:
        r, n_dec = tp.repair_page(doc[i])
        if n_dec and tp.quality(tp.norm(r))[1] >= tp.quality(tp.norm(pg[i]))[1]:
            pg[i] = r
            n_fix += 1
    if n_fix:
        if not orig.exists():
            orig.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cache, orig)
        with gzip.open(cache, "wt", encoding="utf-8") as f:
            json.dump(pg, f, ensure_ascii=False)
    return dict(code=code, report_year=ry, pages=len(pg), repaired=n_fix, still_garbled=sum(garbled(t) for t in pg))


def main():
    jobs = [(c, y, r["local_path"]) for (c, y), r in sorted(reports().items())]
    rows = []
    with ProcessPoolExecutor(max_workers=6) as ex:
        for i, row in enumerate(ex.map(repair_one, jobs, chunksize=4), 1):
            rows.append(row)
            if i % 100 == 0:
                print(f"  {i}/{len(jobs)}", flush=True)
    write_csv(RAW / "repair_log.csv", rows, ["code", "report_year", "pages", "repaired", "still_garbled"])
    fixed = [r for r in rows if r["repaired"]]
    print(f"{len(fixed)} of {len(rows)} reports repaired, {sum(r['repaired'] for r in fixed)} pages; "
          f"pages still garbled after repair: {sum(r['still_garbled'] for r in rows)}")


if __name__ == "__main__":
    main()
