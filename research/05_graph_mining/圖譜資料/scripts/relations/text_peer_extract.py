"""Extract the business-description section (營運概況 > 業務內容) of every local annual report.

Input : raw/annual_reports/FY20xx/manifest.csv + the PDFs it names (no downloads).
Output: raw/text_peer/text/FY20xx/<code>.txt     extracted section text (NFKC-normalised)
        raw/text_peer/extract_log.csv            one row per manifest row (status, pages, quality)
        raw/text_peer/ocr/FY20xx/<code>/pNNN.txt OCR cache (only with --ocr)

Section = from the "業務內容" heading of chapter 營運概況 up to the first following heading of the next
sub-chapter (市場及產銷概況 / 市場及業務概況 / 跨業及共同行銷 / 從業員工 ...), capped at MAX_CHARS.
In the standard layout (年報應行記載事項準則 §18 營運概況) that is 業務範圍 (所營業務、營業比重、
商品項目、計畫開發之新商品), 產業概況, 技術及研發概況, 長短期業務發展計畫.
Start candidates, strongest first:
  1. "業務內容" with "營運概況" in the preceding 1,500 characters (same or previous page);
  2. "業務內容" followed within 120 non-space characters by 業務範圍/所營業務/主要內容/營業比重…;
  3. "業務範圍"/"所營業務之主要內容" with the same anchor or confirmation as 1/2.
Table-of-contents pages are skipped; a start whose section is shorter than MIN_SECTION is rejected.

Text-layer repairs (logged per document):
- NFKC folds Kangxi radicals / compatibility ideographs into normal ideographs; 巿 -> 市.
- Big5 glyph-order fonts: ETen-B5 / DFKaiShu fonts embedded without a ToUnicode map give glyph ids
  instead of characters. Glyph id = 499 + position in Big5 order from A140 (unused row A3C0-A3FE
  skipped); half-width glyphs are shifted by one. Spans that look like this garbage are decoded.
- Anything still unreadable (images, other broken maps) is OCR'd with --ocr: Windows' built-in OCR
  (Windows.Media.Ocr, zh-Hant-TW) through text_peer_winocr.ps1 — no new package, Traditional output.
  Only "bad" pages between 8% and 75% of the report are OCR'd (the section is always in that range).

Re-runnable: rows already ok are reused unless --refresh; --only FY2022:2330,... redoes listed rows.
Run: python -u text_peer_extract.py [--refresh] [--ocr] [--only FY2022:2330,FY2023:2882]
"""
import csv
import os
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]            # TZZ/圖譜資料
HERE = Path(__file__).resolve().parent
AR = ROOT / "raw" / "annual_reports"
OUT = ROOT / "raw" / "text_peer"
TEXT = OUT / "text"
OCR = OUT / "ocr"
LOG = OUT / "extract_log.csv"
LOG_FIELDS = ["fy", "code", "name", "filename", "announce_date", "status", "start_page", "end_page",
              "start_rule", "end_marker", "n_chars", "n_cjk", "common_ratio", "weird_ratio", "big5_decoded_pages",
              "ocr_pages", "note"]

MAX_CHARS = 30000      # cap on the extracted section (financial holdings run 20+ pages)
MAX_PAGES = 30         # never read more than this many pages after the start
MIN_SECTION = 600      # non-space characters; a shorter section is a false start
OCR_RANGE = (0.08, 0.75)
OCR_DPI = 150


def sp(word):
    """Regex for a word whose characters may be separated by whitespace (PDF layout artefact)."""
    return r"\s*".join(map(re.escape, word))


def alt(*words):
    return re.compile("|".join(sp(w) for w in words))


START = alt("業務內容")
START_FALLBACK = alt("業務範圍", "所營業務之主要內容", "所營業務主要內容")
CHAPTER = alt("營運概況")
CONFIRM = re.compile("業務範圍|所營業務|主要內容|營業比重|營業項目|主要業務|經營業務|業務概況|產業概況")
END = alt("市場及產銷概況", "市場及業務概況", "市場及營運概況", "市場及產銷", "市場、產銷概況",
          "跨業及共同行銷", "從業員工", "環保支出資訊", "勞資關係")
# Chapter-5 headings; three or more of them close together = a heading list, not a heading.
LIST_WORDS = alt("業務內容", "市場及產銷概況", "市場及業務概況", "從業員工", "環保支出", "勞資關係",
                 "資通安全", "重要契約", "企業責任", "跨業及共同行銷", "人力資源")
TOC_LEADER = re.compile(r"(\.{4,}|…{2,}|‧{4,}|·{4,}|-{6,}\s*\d)")

# Most frequent characters in Chinese annual-report prose; a real text layer has many of them.
COMMON = set("的公司之及與為於年度業務產品市場客戶本主要等以其有在發展技術營收資金新服合作提供"
             "製造銷售研發生產中國台灣全球需求成長投資管理經營營運規劃策略持續包括相關提升")
CJK = re.compile(r"[一-鿿]")
CJK_SPACE = re.compile(r"(?<=[　-〿一-鿿！-～]) +(?=[　-〿一-鿿！-～])")


def norm(t):
    # 巿 (U+5DFF) is a look-alike some reports type for 市 (e.g. 良維「巿場及產銷概況」)
    return unicodedata.normalize("NFKC", t).replace("巿", "市")


def nospace(t):
    return re.sub(r"\s", "", t)


def is_toc(page_text):
    return len(TOC_LEADER.findall(page_text)) >= 4 or bool(re.search(sp("目錄"), page_text[:300]))


def quality(t):
    cjk = CJK.findall(t)
    common = sum(1 for c in cjk if c in COMMON)
    return len(cjk), (common / len(cjk) if cjk else 0.0)


def page_bad(t):
    n_cjk, ratio = quality(t)
    return n_cjk < 30 or ratio < 0.08


def weird_ratio(t):
    """Share of non-space characters in ranges where broken font maps land (Ext-A, Yi, Hangul, PUA...)."""
    s = nospace(t)
    w = sum(1 for ch in s if garbage_like(ord(ch)) or 0xA000 <= ord(ch) < 0xD800 or 0xE000 <= ord(ch) < 0xF900)
    return w / len(s) if s else 0.0


def page_suspicious(t):
    return page_bad(t) or weird_ratio(t) > 0.03


# ---------------------------------------------------------------- Big5 glyph-order repair
def big5_glyph(c):
    """Glyph id -> character (see module doc). Verified on 6139/2356 FY2022 (董事會多元化 ...)."""
    idx = c - 499
    if idx < 0:
        return None
    if idx >= 408:
        idx += 63
    lead, r = 0xA1 + idx // 157, idx % 157
    if lead > 0xF9:
        return None
    trail = 0x40 + r if r < 63 else 0xA1 + r - 63
    try:
        return bytes([lead, trail]).decode("cp950")
    except UnicodeDecodeError:
        return None


def garbage_like(c):
    """Code points where Big5-glyph garbage lands but real annual-report text almost never does."""
    return 0x1F4 <= c < 0x2000 or 0x2C00 <= c < 0x2E80 or 0x3100 <= c < 0x4E00


def decode_span(chars):
    out = []
    for ch in chars:
        c = ord(ch)
        if c >= 500:
            out.append(big5_glyph(c) or " ")
        elif 0x21 <= c < 0x80:
            out.append(chr(c - 1))
        else:
            out.append(ch)
    return "".join(out)


def repair_page(page):
    """Page text with garbage-looking spans decoded; returns (text, n_spans_decoded)."""
    lines, n_dec = [], 0
    for b in page.get_text("rawdict")["blocks"]:
        for ln in b.get("lines", []):
            parts = []
            for span in ln["spans"]:
                chars = "".join(ch["c"] for ch in span["chars"])
                g = sum(1 for ch in chars if garbage_like(ord(ch)))
                if g >= 2 and g > len(CJK.findall(chars)):
                    parts.append(decode_span(chars))
                    n_dec += 1
                else:
                    parts.append(chars)
            lines.append("".join(parts))
    return "\n".join(lines), n_dec


def needs_repair(t):
    return sum(1 for ch in t if garbage_like(ord(ch))) >= 15


# ---------------------------------------------------------------- OCR (Windows.Media.Ocr)
def ocr_pages(doc, pages, cache_dir):
    """OCR the given 0-based pages (cached as pNNN.txt); returns {page: text}."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    todo = [i for i in pages if not (cache_dir / f"p{i + 1:03d}.txt").exists()]
    if todo:
        lst = cache_dir / "_list.txt"
        rows = []
        for i in todo:
            png = cache_dir / f"p{i + 1:03d}.png"
            doc[i].get_pixmap(dpi=OCR_DPI).save(str(png))
            rows.append(f"{png}\t{cache_dir / f'p{i + 1:03d}.txt'}")
        lst.write_text("\n".join(rows), encoding="utf-8")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(HERE / "text_peer_winocr.ps1"), str(lst)], capture_output=True, timeout=3600)
        for i in todo:
            (cache_dir / f"p{i + 1:03d}.png").unlink(missing_ok=True)
        lst.unlink(missing_ok=True)
    out = {}
    for i in pages:
        f = cache_dir / f"p{i + 1:03d}.txt"
        if f.exists():
            out[i] = CJK_SPACE.sub("", norm(f.read_text(encoding="utf-8")))
    return out


# ---------------------------------------------------------------- section finder
class Pages:
    """Lazy, repaired page texts of one document."""

    def __init__(self, doc, ocr_text=None, force_ocr=False):
        self.doc, self.ocr_text, self.cache = doc, ocr_text or {}, {}
        self.force_ocr = force_ocr      # use OCR text wherever it exists (text layer subtly broken)
        self.b5, self.ocr = [], []

    def __len__(self):
        return self.doc.page_count

    def __getitem__(self, i):
        if i not in self.cache:
            t = norm(self.doc[i].get_text())
            if needs_repair(t):
                r, n_dec = repair_page(self.doc[i])
                r = norm(r)
                if n_dec and quality(r)[1] >= quality(t)[1]:
                    t = r
                    self.b5.append(i + 1)
            o = self.ocr_text.get(i)
            better = o and quality(o)[0] >= max(30, 0.5 * quality(t)[0]) and weird_ratio(o) < weird_ratio(t)                 and quality(o)[1] >= quality(t)[1] - 0.02
            if o and ((self.force_ocr and quality(o)[0] >= 30) or (page_suspicious(t) and better)):
                t = o
                self.ocr.append(i + 1)
            self.cache[i] = t
        return self.cache[i]


def in_heading_list(text, m):
    """True when the match sits in a list of chapter headings (TOC, chapter cover, mini-TOC)."""
    window = text[max(0, m.start() - 80): m.end() + 80]
    found = {nospace(x.group(0)) for x in LIST_WORDS.finditer(window)}
    return len(found - {nospace(m.group(0))}) >= 2


def section_from(pages, i, pos):
    """Text from the top of page i until the first real END heading after offset pos, or the caps.
    The whole start page is kept: designed layouts scramble the reading order within a page.
    Returns (text, text_after_start, end_page, end_marker)."""
    n = len(pages)
    head, buf, j = pages[i][:pos], pages[i][pos:], i
    searched = 4
    while True:
        e = next((x for x in END.finditer(buf, searched) if not in_heading_list(buf, x)), None)
        if e:
            body = buf[:e.start()]
            return head + body, body, j + 1, nospace(e.group(0))
        if len(buf) >= MAX_CHARS or j + 1 >= min(n, i + MAX_PAGES):
            return (head + buf)[:MAX_CHARS], buf[:MAX_CHARS], j + 1, "cap"
        searched = max(4, len(buf) - 40)
        j += 1
        buf += "\n" + pages[j]


def find_section(pages):
    """Return dict(start_page, end_page, end_marker, start_rule, text) or None."""
    n = len(pages)

    def anchored(i, m):
        before = pages[i][max(0, m.start() - 300):m.start()]
        if i > 0 and len(before) < 300:
            before = pages[i - 1][-(300 - len(before)):] + before
        return bool(CHAPTER.search(before))

    def confirmed(i, m):
        after = pages[i][m.end(): m.end() + 400] + (pages[i + 1][:400] if i + 1 < n else "")
        return bool(CONFIRM.search(nospace(after)[:120]))

    rules = [("業務內容+營運概況", START, anchored),
             ("業務內容+業務範圍", START, confirmed),
             ("業務範圍+錨點", START_FALLBACK, lambda i, m: anchored(i, m) or confirmed(i, m))]
    for name, pat, ok in rules:
        for i in range(2, n):
            t = pages[i]
            if is_toc(t) or not pat.search(t):
                continue
            for m in pat.finditer(t):
                quoted = t[m.end(): m.end() + 3].lstrip()[:1] in ("」", "』", "\"")
                if quoted or in_heading_list(t, m) or not ok(i, m):
                    continue
                text, body, end_page, marker = section_from(pages, i, m.start())
                if len(nospace(body)) >= MIN_SECTION:
                    return dict(start_page=i + 1, end_page=end_page, end_marker=marker,
                                start_rule=name, text=text[:MAX_CHARS])
    return None


def good_text(t):
    n_cjk, ratio = quality(t)
    return n_cjk >= 500 and ratio >= 0.08 and weird_ratio(t) <= 0.02


def compact(pages):
    """[3,4,5,9] -> '3-5;9'"""
    out, run = [], []
    for p in sorted(set(pages)) + [None]:
        if run and p is not None and p == run[-1] + 1:
            run.append(p)
            continue
        if run:
            out.append(f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0]))
        run = [p] if p is not None else []
    return ";".join(out)


def work(job):
    fy, code, pdf, dst, use_ocr = job
    import fitz
    fitz.TOOLS.mupdf_display_errors(False)
    try:
        doc = fitz.open(pdf)
    except Exception as ex:
        return dict(status="open_failed", note=repr(ex)[:120])
    try:
        pages = Pages(doc)
        hit = find_section(pages)
        ocr_note = ""
        if use_ocr and (hit is None or not good_text(hit["text"])):
            # stage A: OCR the unreadable / partly garbled pages only
            n = doc.page_count
            rng = range(int(n * OCR_RANGE[0]), int(n * OCR_RANGE[1]))
            bad = [i for i in rng if page_suspicious(pages[i])]
            pages = Pages(doc, ocr_pages(doc, bad, OCR / fy / code))
            hit = find_section(pages)
            ocr_note = f"ocr_stageA={len(bad)}"
            if hit is None or not good_text(hit["text"]):
                # stage B: text layer readable but subtly broken (e.g. 營 -> 斊): OCR every page in range
                pages = Pages(doc, ocr_pages(doc, list(rng), OCR / fy / code), force_ocr=True)
                hit = find_section(pages)
                ocr_note += f";ocr_stageB={len(rng)}"
    except Exception as ex:
        return dict(status="error", note=repr(ex)[:120])
    fixes = dict(big5_decoded_pages=compact(pages.b5), ocr_pages=compact(pages.ocr), note=ocr_note)
    if not hit:
        sample = "".join(pages.cache[i] for i in sorted(pages.cache)[:60])
        n_cjk, ratio = quality(sample)
        status = "garbled_text_layer" if ratio < 0.08 else "section_not_found"
        return dict(status=status, n_cjk=n_cjk, common_ratio=f"{ratio:.3f}", **fixes)
    text = hit.pop("text")
    n_cjk, ratio = quality(text)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")
    status = "ok" if good_text(text) else "low_quality"
    return dict(status=status, n_chars=len(text), n_cjk=n_cjk, common_ratio=f"{ratio:.3f}",
                weird_ratio=f"{weird_ratio(text):.3f}", **hit, **fixes)


def main():
    refresh = "--refresh" in sys.argv
    use_ocr = "--ocr" in sys.argv
    only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None
    old = {}
    if LOG.exists():
        for r in csv.DictReader(open(LOG, encoding="utf-8-sig", newline="")):
            old[(r["fy"], r["code"])] = r
    rows, jobs = [], []
    for fy_dir in sorted(AR.glob("FY20*")):
        fy = fy_dir.name
        for r in csv.DictReader(open(fy_dir / "manifest.csv", encoding="utf-8-sig", newline="")):
            row = {k: "" for k in LOG_FIELDS}
            row.update(fy=fy, code=r["code"], name=r["name"], filename=r["filename"],
                       announce_date=r["announce_date"])
            rows.append(row)
            pdf = fy_dir / r["filename"] if r["filename"] else None
            if not r["status"].startswith("ok") or pdf is None or not pdf.exists():
                row.update(status="no_report", note=r["status"][:80])
                continue
            dst = TEXT / fy / f"{r['code']}.txt"
            key = (fy, r["code"])
            if only is not None:
                redo = f"{fy}:{r['code']}" in only
            else:
                redo = refresh or key not in old or old[key]["status"] != "ok" or not dst.exists()
            if not redo:
                row.update({k: old[key].get(k, "") for k in LOG_FIELDS})
                continue
            dst.unlink(missing_ok=True)
            jobs.append((row, (fy, r["code"], str(pdf), dst, use_ocr)))
    print(f"{len(rows)} manifest rows, {len(jobs)} to extract (ocr={'on' if use_ocr else 'off'})", flush=True)
    with ProcessPoolExecutor(max_workers=min(6, os.cpu_count() or 2)) as ex:
        for i, ((row, _), res) in enumerate(zip(jobs, ex.map(work, [j for _, j in jobs], chunksize=1)), 1):
            row.update(res)
            if i % 25 == 0:
                print(f"  {i}/{len(jobs)}", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(LOG, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LOG_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for fy in sorted({r["fy"] for r in rows}):
        print(fy, dict(Counter(r["status"] for r in rows if r["fy"] == fy)))


if __name__ == "__main__":
    main()
