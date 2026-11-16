"""Cut the 「主要原料之供應狀況」 section out of each annual-report PDF.

For every requested code, find heading lines (<=30 chars) matching 主要原(物)?料之?供應狀況, pick the
real section (not the table-of-contents hit), and write the text from that heading to the next sibling
heading (max MAX_PAGES pages) to <out>/<code>_raw_material.txt. Pages are marked
"=====PAGE n=====" (n = 1-based PDF page number). Codes with no section are logged and reported.

Headings and section ends are matched on NFKC-normalized lines with whitespace/control characters
removed (some PDFs use CJK compatibility ideographs such as U+F9BE 料 / U+F9FA 狀); the text that is
written is always the original line text.

--year Y   fiscal year to read: raw/annual_reports/FY<Y>/ (default 2025). Output goes to raw/sections/
           for 2025 and to raw/sections/FY<Y>/ for other years, unless --out is given.
--out DIR  override the output directory (e.g. a temp dir for a regression check).
--jobs N   parallel PDF workers (default 4).

Usage:  py -3.14 -I -u extract_raw_material_sections.py 2330 6239 ...
        py -3.14 -I -u extract_raw_material_sections.py --all [--year 2024] [--out DIR]
"""
import argparse
import csv
import re
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import fitz  # PyMuPDF

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # TZZ/圖譜資料
SECTIONS_ROOT = ROOT / "raw" / "sections"

HEADING = re.compile(r"主要原[物、漿]{0,3}料之?供應狀況")  # also 主要原、漿料之供應狀況 (1815)
# Sibling headings that end the section: (四)/（四）..., 最近二年度任一年度..., 主要進銷貨...
END = re.compile(
    r"^[（(]\s*[四五六七八九十]\s*[)）]"            # (四) / （四）...
    r"|^[四五六七八九十]\s*[、.．]"                   # 四、 / 四.
    r"|^\d+(?:\.\d+){1,3}\s*[一-鿿]"        # 2.4 最近二年度... / 5.3.6 品質...
    r"|最近[二兩2]年度(?:任一年度)?(?:中)?(?:曾)?[占佔]"
    r"|主要進(?:、)?銷貨"
    r"|主要(?:進貨|銷貨)(?:客戶|供應商|廠商)"
)
MAX_PAGES = 3
SKIP_TOC_PAGES = 8  # pages <= this are treated as TOC unless nothing else exists


_DROP = re.compile(r"[\s\x00-\x1f\x7f]+")


def norm(line):
    """Matching form of a line: NFKC, no whitespace or control characters."""
    return _DROP.sub("", unicodedata.normalize("NFKC", line))


def page_lines(doc):
    """[(page_no, [lines])] with 1-based page numbers."""
    out = []
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        out.append((i, [ln.rstrip() for ln in text.splitlines()]))
    return out


def find_candidates(pages):
    """All (page_idx, line_idx) heading hits (line <=30 chars after strip)."""
    hits = []
    for pi, (_, lines) in enumerate(pages):
        for li, ln in enumerate(lines):
            s = norm(ln)
            if len(s) <= 30 and HEADING.search(s):
                hits.append((pi, li))
    return hits


def cut(pages, pi, li):
    """Text from the heading to the next sibling heading (max MAX_PAGES pages). Returns (text, last_page_no)."""
    chunks = []
    last_page = pages[pi][0]
    for k in range(pi, min(pi + MAX_PAGES, len(pages))):
        pno, lines = pages[k]
        start = li if k == pi else 0
        buf = []
        ended = False
        for j in range(start, len(lines)):
            ln = lines[j]
            # the heading line itself never ends the section; check later lines only
            if not (k == pi and j == li) and END.search(norm(ln)):
                ended = True
                break
            buf.append(ln)
        chunks.append(f"=====PAGE {pno}=====\n" + "\n".join(buf))
        last_page = pno
        if ended:
            break
    return "\n".join(chunks), last_page


def cut_pdf(pdf):
    """-> (status, text, info). status: 'ok' or 'no_heading'. info = log text."""
    with fitz.open(pdf) as doc:
        pages = page_lines(doc)
    hits = find_candidates(pages)
    if not hits:
        return "no_heading", "", "NO SECTION FOUND (no heading match)"
    # cut every hit, prefer non-TOC pages, then the longest segment
    cands = []
    for pi, li in hits:
        text, last_page = cut(pages, pi, li)
        cands.append((pages[pi][0] > SKIP_TOC_PAGES, len(text), pi, li, text, last_page))
    cands.sort(key=lambda c: (c[0], c[1]), reverse=True)
    _, n, pi, li, text, last_page = cands[0]
    allpages = [pages[h[0]][0] for h in hits]
    return "ok", text, f"heading hits on pages {allpages}; chose page {pages[pi][0]}..{last_page}, {n} chars"


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("codes", nargs="*", help="company codes (or use --all)")
    ap.add_argument("--all", action="store_true", help="every code with a downloaded report in the manifest")
    ap.add_argument("--year", type=int, default=2025, help="fiscal year (default 2025)")
    ap.add_argument("--out", type=Path, help="output dir (default raw/sections for 2025, raw/sections/FY<year> otherwise)")
    ap.add_argument("--jobs", type=int, default=4, help="parallel PDF workers (default 4)")
    args = ap.parse_args(argv)
    if not args.codes and not args.all:
        ap.print_help()
        return 2

    pdf_dir = ROOT / "raw" / "annual_reports" / f"FY{args.year}"
    out_dir = args.out or (SECTIONS_ROOT if args.year == 2025 else SECTIONS_ROOT / f"FY{args.year}")
    manifest = {}
    with open(pdf_dir / "manifest.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            manifest[r["code"]] = r
    codes = sorted(c for c, r in manifest.items() if r["status"].startswith("ok")) if args.all else args.codes

    out_dir.mkdir(parents=True, exist_ok=True)
    missing, todo = [], []
    for code in codes:
        row = manifest.get(code)
        if not row or not row["filename"] or not (pdf_dir / row["filename"]).exists():
            print(f"{code}: PDF missing")
            missing.append((code, "pdf missing"))
        else:
            todo.append((code, pdf_dir / row["filename"]))

    if args.jobs > 1:
        with ProcessPoolExecutor(max_workers=args.jobs) as ex:
            results = list(ex.map(cut_pdf, [pdf for _, pdf in todo]))
    else:
        results = [cut_pdf(pdf) for _, pdf in todo]
    for (code, _), (status, text, info) in zip(todo, results):
        if status != "ok":
            print(f"{code}: {info}")
            missing.append((code, "no heading"))
            continue
        out = out_dir / f"{code}_raw_material.txt"
        out.write_text(text, encoding="utf-8")
        print(f"{code}: {info} -> {out.name}")
    if missing:
        print("\nNO SECTION:", missing)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
