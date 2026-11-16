"""Download granted Taiwan invention patents (TIPO 專利權資料-發明, API "PatentRights", applclass=1)
by grant/publication year, keep a compact table for the tech_peer build.

Source: 經濟部智慧財產局 專利權及關聯案件資料開放 API, https://cloud.tipo.gov.tw/S220/opdataapi/api/PatentRights
(documentation: raw/open_data/patent/tipo/api_doc_patent.txt, v2.2 2025-11-06). Parameters used:
format=json, applclass=1 (發明), publishbdate/publishedate (公告日期), top=5000 (max), skip, orderby=appl-no.
The API needs a verification code tk. TIPO asks users to apply for their own; the code published by TIPO
itself in the data.gov.tw resource URL of dataset 41663 (發明公開案) also works and is used by default.
Set environment variable TIPO_TK to use your own code instead.

Why TIPO and not USPTO: PatentsView moved to the USPTO Open Data Portal on 2026-03-20; its bulk files
and APIs now require an ODP API key tied to an ID.me-verified USPTO.gov account (see README).

Output (cache, not in git):
  raw/open_data/patent/tipo/rightsI/<year>_<page>.json.gz   raw API pages
  raw/open_data/patent/tipo/compact/<year>.csv.gz           appl_no, patent_no, publish_date, appl_date,
                                                            applicants (|-joined zh::en::country), ipc (|-joined)
Usage:  python -I scripts/relations/open_data_patent_fetch.py [first_year] [last_year]
"""
import csv
import gzip
import io
import json
import math
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import RAW, _curl, fetch, log  # noqa: E402

API = "https://cloud.tipo.gov.tw/S220/opdataapi/api/PatentRights"
DIR = RAW / "patent" / "tipo"
TOP = 5000
GAP = 3.0


def token():
    if os.environ.get("TIPO_TK"):
        return os.environ["TIPO_TK"]
    meta = fetch("https://data.gov.tw/api/v2/rest/dataset/41663", "patent/tipo/dgt_41663.json",
                 use_curl=True)
    d = json.loads(meta.read_text(encoding="utf-8"))
    url = d["result"]["distribution"][0]["resourceDownloadUrl"]
    return re.search(r"[?&]tk=([0-9a-fA-F-]{36})", url).group(1)


def get(params, tk, timeout=600):
    q = "&".join(f"{k}={v}" for k, v in params.items()) + f"&tk={tk}"
    for attempt in range(5):
        time.sleep(GAP)
        try:
            r = _curl(f"{API}?{q}", timeout, "GET", None, {"User-Agent": "Mozilla/5.0 (research; TZZ data-mining course project)"})
            if r.status_code == 200:
                return r.content
            log(f"HTTP {r.status_code} {params}")
        except Exception as e:  # noqa: BLE001 - network/curl errors: back off and retry
            log(f"retry {attempt + 1} {params}: {e}")
        time.sleep(20 * (attempt + 1))
    raise RuntimeError(f"failed {params}")


def compact_rows(payload):
    recs = payload.get("tw-patent-rightsI", {}).get("patentcontent", []) or []
    out = []
    for r in recs:
        pub = r.get("publication-reference", {}) or {}
        app = r.get("application-reference", {}) or {}
        right = r.get("patent-right", {}) or {}
        apps = (r.get("parties", {}) or {}).get("applicants", []) or []
        ipcs = r.get("classification-ipc", []) or []
        out.append({
            "appl_no": app.get("appl-no") or "",
            "patent_no": right.get("patent-no") or pub.get("publish-no") or "",
            "publish_date": pub.get("publish-date") or "",
            "appl_date": app.get("appl-date") or "",
            "applicants": "|".join(f"{(a.get('chinese-name') or '').strip()}::{(a.get('english-name') or '').strip()}::"
                                   f"{(a.get('english-country') or '').strip()}" for a in apps),
            "ipc": "|".join((i.get("ipc-full") or "").strip() for i in ipcs if i.get("ipc-full")),
        })
    return out


def year(y, tk):
    comp = DIR / "compact" / f"{y}.csv.gz"
    if comp.exists():
        return
    base = {"applclass": 1, "publishbdate": f"{y}0101", "publishedate": f"{y}1231"}
    cnt_txt = get({"format": "count", **base}, tk).decode("utf-8", "replace")
    total = int(re.search(r"(\d+)", cnt_txt).group(1))
    pages = math.ceil(total / TOP)
    log(f"{y}: {total} patents, {pages} pages")
    rows = []
    for p in range(pages):
        f = DIR / "rightsI" / f"{y}_{p:02d}.json.gz"
        if f.exists():
            raw = gzip.decompress(f.read_bytes())
        else:
            raw = get({"format": "json", "top": TOP, "skip": p * TOP, "orderby": "appl-no", **base}, tk)
            json.loads(raw)  # validate before caching
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(gzip.compress(raw))
        part = compact_rows(json.loads(raw))
        rows.extend(part)
        log(f"  {y} page {p + 1}/{pages}: {len(part)}")
    if len(rows) != total:
        log(f"WARNING {y}: got {len(rows)} rows, API total {total}")
    comp.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
    comp.write_bytes(gzip.compress(buf.getvalue().encode("utf-8")))


def main():
    first = int(sys.argv[1]) if len(sys.argv) > 1 else 2008
    last = int(sys.argv[2]) if len(sys.argv) > 2 else 2025
    tk = token()
    for y in range(first, last + 1):
        year(y, tk)
    log("done")


if __name__ == "__main__":
    main()
