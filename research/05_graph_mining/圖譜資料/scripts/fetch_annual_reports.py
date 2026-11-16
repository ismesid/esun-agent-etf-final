"""Fetch Chinese annual reports (shareholder-meeting handbooks, mtype=F) of the pool companies
from doc.twse.com.tw into raw/annual_reports/FY<year>/ and keep manifest.csv + candidates.csv.

Usage (Windows, from anywhere):
  py -3.14 -I -u fetch_annual_reports.py --year 115                  # FY2025 reports
  py -3.14 -I -u fetch_annual_reports.py --year 115 --only 2330,2303  # subset
  py -3.14 -I -u fetch_annual_reports.py --year 115 --refresh         # re-list everything

--year is the ROC *listing* (shareholder meeting) year; reports of 資料年度 year-1 are fetched
(115 -> FY2025 = 民國114年度). Only annual-report rows whose 資料年度 equals year-1 are considered;
a company with none gets status not_listed_or_no_report (not retried on resume unless --refresh).

Notes
- Python's ssl rejects the site's certificate chain, so all HTTP goes through curl (schannel,
  verification stays ON).
- The site throttles: a response containing 查詢過量 means wait ~150 s. Requests are spaced >= 7 s.
- Older reports are .zip wrappers (the download request returns the zip directly): the zip is kept as
  <code>_<name>.zip and the PDF inside is extracted next to it; manifest filename = the extracted PDF.
- Resumable: companies whose manifest row is "ok" and whose file exists are skipped (unless --refresh).
- When a company lists several candidate annual-report rows, a revised full report
  (修訂/更正/補正/修正 in 資料細節說明 or 備註, and at least 20% of the largest candidate's size) is preferred, latest upload wins; if no row is marked
  revised the latest upload is taken and the status says REVIEW. All candidates are written to
  candidates.csv. A local file for the same company that is no longer the chosen one is moved to
  superseded/ (never deleted).
"""
import argparse
import csv
import hashlib
import io
import os
import re
import subprocess
import sys
import time
import urllib.parse
import zipfile
from datetime import date
from pathlib import Path

BASE = "https://doc.twse.com.tw/server-java/t57sb01"
SITE = "https://doc.twse.com.tw"
MIN_GAP = 7.0  # seconds between requests to doc.twse.com.tw
THROTTLE_WAIT = 150  # seconds to wait after a 查詢過量 response
MAX_TRIES = 8  # per request (throttle or network error)

MANIFEST_FIELDS = ["code", "name", "filename", "announce_date", "upload_raw", "size", "sha256",
                   "detail_desc", "n_candidates", "status"]
CAND_FIELDS = ["code", "name", "twse_filename", "data_year", "detail_desc", "remark", "upload_raw",
               "size_listed", "amend_note", "chosen"]
REVISED = re.compile(r"修訂|更正|補正|修正")
NO_REPORT = "not_listed_or_no_report"  # no annual-report row of the wanted data year in the listing

_last_request = 0.0


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def curl(url, data=None):
    """GET (or POST when data is given) through curl; handles spacing, throttling, transient errors."""
    global _last_request
    cmd = ["curl", "-sS", "-m", "180", "-A", "Mozilla/5.0", "-L"]
    if data is not None:
        cmd += ["--data", data]
    cmd.append(url)
    last_err = "unknown"
    for attempt in range(1, MAX_TRIES + 1):
        gap = MIN_GAP - (time.time() - _last_request)
        if gap > 0:
            time.sleep(gap)
        r = subprocess.run(cmd, capture_output=True)
        _last_request = time.time()
        body = r.stdout
        if r.returncode != 0 or not body:
            last_err = f"curl rc={r.returncode} {r.stderr[:80]!r}"
            log(f"  request failed ({last_err}), try {attempt}/{MAX_TRIES}")
            time.sleep(5)
            continue
        if not body.startswith((b"%PDF", b"PK")) and len(body) < 200_000 and "查詢過量" in body.decode("cp950", "replace"):
            last_err = "throttled"
            log(f"  throttled (查詢過量), waiting {THROTTLE_WAIT}s, try {attempt}/{MAX_TRIES}")
            time.sleep(THROTTLE_WAIT)
            continue
        return body
    raise RuntimeError(last_err)


def clean(cell):
    return re.sub(r"<[^>]+>|&nbsp;", "", cell).strip()


def parse_listing(html):
    rows = []
    for row in re.findall(r"<tr>(.*?)</tr>", html, flags=re.S):
        c = [clean(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)]
        if len(c) >= 10:
            rows.append(dict(
                data_year=re.sub(r"\D", "", c[1]), detail=c[5], remark=c[6], filename=c[7],
                size_listed=int(re.sub(r"\D", "", c[8]) or 0), upload_raw=c[9],
                amend_note=c[10] if len(c) > 10 else ""))
    return rows


def is_annual_report(r):
    d = r["detail"]
    return "年報" in d and "英文" not in d and "前十大" not in d


def roc_to_iso(raw):
    m = re.match(r"\s*(\d{2,3})/(\d{1,2})/(\d{1,2})", raw)
    if not m:
        raise ValueError(f"bad ROC date: {raw!r}")
    return date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3))).isoformat()


def choose(cands):
    """Return (chosen_row, note). note is empty for a single candidate."""
    if len(cands) == 1:
        return cands[0], ""
    biggest = max(c["size_listed"] for c in cands)
    # a file under 20% of the largest candidate is a few amendment pages, not a full report
    full = [c for c in cands if c["size_listed"] >= 0.2 * biggest]
    revised = [c for c in full if REVISED.search(c["detail"]) or REVISED.search(c["remark"])]
    if revised:
        pick = max(revised, key=lambda c: c["upload_raw"])
        earlier = [c for c in cands if c is not pick]
        note = (f"multi{len(cands)}: chose revised full report「{pick['detail']}」{pick['upload_raw'][:9]} "
                f"over " + "; ".join(f"「{c['detail']}」{c['upload_raw'][:9]}" for c in earlier))
    else:
        pick = max(full, key=lambda c: c["upload_raw"])
        note = f"multi{len(cands)}: no revised marker, took latest upload -- REVIEW"
    if len(full) < len(cands):
        note += "; skipped partial file(s) <20% of largest candidate: " + ", ".join(
            f"「{c['detail']}」{c['size_listed']} bytes" for c in cands if c not in full)
    return pick, note


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, fields, rows):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def fetch_one(code, name, year, out, cand_rows):
    """List the company's reports, choose one, make sure the file is on disk. Returns manifest row."""
    row = dict(code=code, name=name, filename="", announce_date="", upload_raw="", size="", sha256="",
               detail_desc="", n_candidates=0, status="")
    html = curl(f"{BASE}?step=1&colorchg=1&co_id={code}&year={year}&mtype=F&dtype=").decode("cp950", "replace")
    if "公司名稱" not in html and "查無" not in html:  # neither a listing nor a clean "no data" page
        raise RuntimeError(f"unexpected listing page ({len(html)} chars)")
    listed = [r for r in parse_listing(html) if is_annual_report(r)]
    # only reports of the wanted fiscal year (資料年度 = listing year - 1); other data years are ignored
    cands = [r for r in listed if r["data_year"] == str(year - 1)]
    row["n_candidates"] = len(cands)
    if not cands:
        other = sorted({r["data_year"] for r in listed})
        row["status"] = NO_REPORT + (f"; annual_report_rows_for_other_data_years={','.join(other)}" if other else "")
        return row
    pick, note = choose(cands)
    for c in cands:
        cand_rows.append(dict(
            code=code, name=name, twse_filename=c["filename"], data_year=c["data_year"],
            detail_desc=c["detail"], remark=c["remark"], upload_raw=c["upload_raw"],
            size_listed=c["size_listed"], amend_note=c["amend_note"], chosen="Y" if c is pick else "N"))
    is_zip = pick["filename"].lower().endswith(".zip")
    # older reports are .zip wrappers: keep the zip as <code>_<name>.zip, the extracted PDF is the report
    zip_dest = out / f"{code}_{pick['filename']}" if is_zip else None
    local = f"{code}_{Path(pick['filename']).stem}.pdf" if is_zip else f"{code}_{pick['filename']}"
    dest = out / local
    row.update(filename=local, upload_raw=pick["upload_raw"], announce_date=roc_to_iso(pick["upload_raw"]),
               detail_desc=pick["detail"])
    flags = []
    if pick["data_year"] != str(year - 1):
        flags.append(f"data_year={pick['data_year']} (expected {year - 1})")
    have = dest.exists() and (zip_dest.exists() if is_zip else dest.stat().st_size == pick["size_listed"])
    if not have:
        for attempt in range(1, 4):  # a truncated zip (seen: cut at exactly 4 MiB) is re-requested
            resp = curl(BASE, data=urllib.parse.urlencode(
                {"colorchg": 1, "step": 9, "kind": "F", "co_id": code, "filename": pick["filename"]}))
            if resp.startswith(b"PK"):  # a zip is returned directly, not via a /pdf/ link page
                data = resp
            else:
                m = re.search(r"/pdf/[^'\"<>\s]+", resp.decode("cp950", "replace"))
                if not m:
                    row["status"] = "error:no_pdf_link"
                    return row
                data = curl(SITE + m.group(0))
            if not is_zip or zipfile.is_zipfile(io.BytesIO(data)):
                break
            log(f"  zip incomplete ({len(data)} bytes, listed {pick['size_listed']}), try {attempt}/3")
        if is_zip:
            if not zipfile.is_zipfile(io.BytesIO(data)):
                row["status"] = f"error:zip_incomplete({len(data)} of {pick['size_listed']} bytes)"
                return row
            if len(data) != pick["size_listed"]:
                flags.append(f"size_mismatch(listed {pick['size_listed']}, got {len(data)})")
            part = zip_dest.with_suffix(".part")
            part.write_bytes(data)
            os.replace(part, zip_dest)
            with zipfile.ZipFile(zip_dest) as z:
                pdfs = [i for i in z.infolist() if i.filename.lower().endswith(".pdf")]
                if not pdfs:
                    row["status"] = "error:zip_without_pdf"
                    return row
                member = max(pdfs, key=lambda i: i.file_size)
                payload = z.read(member)
            if not payload.startswith(b"%PDF"):
                row["status"] = "error:zip_member_not_pdf"
                return row
            flags.append(f"zip_extracted({len(pdfs)} pdf in zip, took largest)" if len(pdfs) > 1 else "zip_extracted")
            part = dest.with_suffix(".part")
            part.write_bytes(payload)
            os.replace(part, dest)
        else:
            if not data.startswith(b"%PDF"):
                row["status"] = "error:not_pdf"
                return row
            if len(data) != pick["size_listed"]:
                flags.append(f"size_mismatch(listed {pick['size_listed']}, got {len(data)})")
            part = dest.with_suffix(".part")
            part.write_bytes(data)
            os.replace(part, dest)
        flags.append("downloaded")
    else:
        flags.append("local_verified")
    # any other local file of this company is superseded by the choice
    for other in out.glob(f"{code}_*.pdf"):
        if other.name != local:
            (out / "superseded").mkdir(exist_ok=True)
            os.replace(other, out / "superseded" / other.name)
            flags.append(f"moved {other.name} to superseded/")
    row["size"] = dest.stat().st_size
    row["sha256"] = sha256_of(dest)
    row["status"] = "; ".join(["ok"] + ([note] if note else []) + flags)
    return row


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, required=True, help="ROC listing year, e.g. 115 (-> FY2025 reports)")
    ap.add_argument("--out", type=Path, help="output dir (default raw/annual_reports/FY<year+1910>)")
    ap.add_argument("--pool", type=Path, default=here.parent.parent / "候選池資料" / "主題候選池_AI硬體104家.csv")
    ap.add_argument("--only", help="comma-separated codes to process")
    ap.add_argument("--refresh", action="store_true", help="re-list companies already marked ok")
    args = ap.parse_args()
    out = args.out or here.parent / "raw" / "annual_reports" / f"FY{args.year + 1910}"
    out.mkdir(parents=True, exist_ok=True)

    pool = [(r["code"].strip(), r["name"].strip())
            for r in csv.DictReader(open(args.pool, encoding="utf-8-sig", newline=""))]
    only = set(args.only.split(",")) if args.only else None
    order = [c for c, _ in pool]
    manifest = {r["code"]: r for r in read_csv(out / "manifest.csv")}
    cands = {}
    for r in read_csv(out / "candidates.csv"):
        cands.setdefault(r["code"], []).append(r)

    def save():
        write_csv(out / "manifest.csv", MANIFEST_FIELDS, [manifest[c] for c in order if c in manifest])
        write_csv(out / "candidates.csv", CAND_FIELDS,
                  [r for c in order for r in cands.get(c, []) if len(cands[c]) > 1])

    todo = [(c, n) for c, n in pool if (only is None or c in only)]
    for i, (code, name) in enumerate(todo, 1):
        prev = manifest.get(code)
        if prev and not args.refresh and (
                prev["status"].startswith(NO_REPORT)
                or (prev["status"].startswith("ok") and (out / prev["filename"]).exists())):
            continue
        log(f"[{i}/{len(todo)}] {code} {name}")
        rows = []
        try:
            row = fetch_one(code, name, args.year, out, rows)
        except Exception as e:  # noqa: BLE001 - record and continue; rerun resumes
            row = dict(code=code, name=name, filename="", announce_date="", upload_raw="", size="",
                       sha256="", detail_desc="", n_candidates=0, status=f"error:{type(e).__name__}:{e}")
        manifest[code] = row
        if rows:
            cands[code] = rows
        elif row["status"].startswith(NO_REPORT):
            cands.pop(code, None)
        save()
        log(f"  -> {row['status']}")
    save()
    bad = [c for c in order if c in manifest and not manifest[c]["status"].startswith(("ok", NO_REPORT))]
    nore = [c for c in order if c in manifest and manifest[c]["status"].startswith(NO_REPORT)]
    log(f"finished: {len(manifest)} manifest rows, {len(nore)} no report: {nore}, {len(bad)} failed: {bad}")


if __name__ == "__main__":
    sys.exit(main())
