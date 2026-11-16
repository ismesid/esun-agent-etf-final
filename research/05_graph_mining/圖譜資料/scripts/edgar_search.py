"""S2 (SEC EDGAR 10-K / 20-F) search + snippet extraction for the supply-chain graph.

Subcommand `search`:  py -3.14 -I -X utf8 scripts/edgar_search.py search 2330 2317 ...
  1. reads the exact phrases for the given pool codes from ref/edgar_names.csv (code,phrase);
  2. pages through the EDGAR full-text search API for every phrase (forms 10-K, 20-F);
  3. downloads every distinct hit document once (cached in raw/edgar/docs/, never re-downloaded),
     converts it to plain text (cached in raw/edgar/text/);
  4. writes raw/edgar/hits_pilot.csv (raw search hits), raw/edgar/search_summary_pilot.json and
     raw/edgar/snippets_pilot.jsonl (one record per (document, pool code), all +-300 char windows).
  `--search-only` stops after step 2/hits csv.

Subcommand `prepare`: py -3.14 -I -X utf8 scripts/edgar_search.py prepare
  reads raw/edgar/pilot_classified.csv (written by the classifier) and writes
  raw/edgar/pilot_disclosures.csv, pilot_new_nodes.csv, pilot_new_alias.csv.
  It does not touch disclosures.csv / nodes.csv / ref/alias.csv.

The SEC User-Agent (contains a contact address) is read at runtime from raw/sec_user_agent.txt and is
never printed, logged or written anywhere else.  Rate limit: <= 4 requests/second.  A 403 stops the run.
"""
import argparse
import csv
import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent  # TZZ/圖譜資料
RAW = ROOT / "raw" / "edgar"
DOCS, TEXT, SEARCH_CACHE = RAW / "docs", RAW / "text", RAW / "search"
UA_FILE = ROOT / "raw" / "sec_user_agent.txt"
NAMES_CSV = ROOT / "ref" / "edgar_names.csv"
HITS_CSV = RAW / "hits_pilot.csv"
SUMMARY_JSON = RAW / "search_summary_pilot.json"
SNIPPETS = RAW / "snippets_pilot.jsonl"
FETCH_LOG = RAW / "fetch_log.csv"
TICKERS_JSON = RAW / "company_tickers_exchange.json"
CLASSIFIED = RAW / "pilot_classified.csv"
OUT_DISC = RAW / "pilot_disclosures.csv"
OUT_NODES = RAW / "pilot_new_nodes.csv"
OUT_ALIAS = RAW / "pilot_new_alias.csv"

EFTS = "https://efts.sec.gov/LATEST/search-index"
TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
MIN_INTERVAL = 0.27  # seconds between requests -> < 4 per second
WINDOW = 300
EXTRACTED_BY = "llm:claude-sonnet-5-5"


# ------------------------------------------------------------------ HTTP
class Http:
    def __init__(self):
        ua = UA_FILE.read_text(encoding="utf-8").strip()
        if not ua:
            sys.exit("raw/sec_user_agent.txt is empty")
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": ua, "Accept-Encoding": "gzip, deflate"})
        self.last = 0.0
        self.status = Counter()
        RAW.mkdir(parents=True, exist_ok=True)
        if not FETCH_LOG.exists():
            FETCH_LOG.write_text("time,kind,status,bytes,url\n", encoding="utf-8")

    def get(self, url, kind, params=None):
        """GET with rate limit. 403 -> exit. 429/5xx -> up to 4 retries with back-off. Returns bytes or None."""
        for attempt in range(1, 5):
            wait = MIN_INTERVAL - (time.monotonic() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                r = self.s.get(url, params=params, timeout=90)
                status, body, full = r.status_code, r.content, r.url
            except requests.RequestException as e:
                status, body, full = -1, b"", url
                print(f"  network error {type(e).__name__} on {kind}", file=sys.stderr)
            self.status[status] += 1
            with open(FETCH_LOG, "a", encoding="utf-8", newline="") as f:
                csv.writer(f).writerow([datetime.now().isoformat(timespec="seconds"), kind, status, len(body), full])
            if status == 200:
                return body
            if status == 403:
                sys.exit(f"HTTP 403 from SEC ({kind}) even with User-Agent: stopping, no workaround. url={full}")
            if status == 404:
                return None
            time.sleep(5 * attempt)  # 429 / 5xx / network: back off and retry
        return None


# ------------------------------------------------------------------ names
def load_names():
    names = defaultdict(list)
    with open(NAMES_CSV, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            names[r["code"]].append(r["phrase"])
    return names


def phrase_regex(phrase):
    # exact phrase, case-insensitive, any whitespace between words, no letter/digit glued on either side
    body = r"\s+".join(re.escape(w) for w in phrase.split())
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", re.I)


# ------------------------------------------------------------------ search
def parse_display_name(dn):
    m = re.match(r"^(.*?)\s{2,}(?:\(([^)]*)\)\s+)?\(CIK (\d+)\)\s*$", dn)
    if m:
        return m.group(1).strip(), (m.group(2) or "").strip()
    return dn.strip(), ""


def efts_search(http, phrase, start, end):
    hits, offset, total = [], 0, None
    while True:
        params = {"q": f'"{phrase}"', "forms": "10-K,20-F", "dateRange": "custom",
                  "startdt": start, "enddt": end, "from": offset}
        key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]
        cache = SEARCH_CACHE / f"{key}.json"
        if cache.exists():
            data = json.loads(cache.read_text(encoding="utf-8"))
        else:
            body = http.get(EFTS, "search", params=params)
            if body is None:
                sys.exit(f"search failed for {phrase!r} offset {offset}")
            data = json.loads(body)
            SEARCH_CACHE.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        total = data["hits"]["total"]["value"]
        page = data["hits"]["hits"]
        hits.extend(page)
        offset += len(page)
        if not page or offset >= total:
            break
    return total, hits


def hit_to_doc(h):
    s = h["_source"]
    adsh, filename = h["_id"].split(":", 1)
    cik = str(int(s["ciks"][0]))
    name, tickers = parse_display_name(s["display_names"][0])
    return {
        "accession": adsh, "filename": filename, "filer_cik": cik, "filer_name": name,
        "display_tickers": tickers, "form": s.get("form") or s.get("file_type"),
        "file_date": s["file_date"], "period_ending": s.get("period_ending") or "",
        "biz_states": ";".join(s.get("biz_states") or []), "inc_states": ";".join(s.get("inc_states") or []),
        "biz_locations": ";".join(s.get("biz_locations") or []), "sics": ";".join(s.get("sics") or []),
        "n_ciks": len(s["ciks"]),
    }


def doc_url(d):
    return f"https://www.sec.gov/Archives/edgar/data/{d['filer_cik']}/{d['accession'].replace('-', '')}/{d['filename']}"


def doc_key(d):
    return f"{d['accession'].replace('-', '')}__{d['filename']}"


# ------------------------------------------------------------------ html -> text
_BLOCK = re.compile(r"(?i)</(?:p|div|tr|li|ul|ol|h[1-6]|table|section|article|blockquote|title)\s*>|<br\s*/?>|<hr\s*/?>")
_CELL = re.compile(r"(?i)</t[dh]\s*>")


def html_to_text(raw):
    try:
        html = raw.decode("utf-8")
    except UnicodeDecodeError:
        html = raw.decode("cp1252", errors="replace")
    html = _BLOCK.sub(lambda m: m.group(0) + "\n", html)
    html = _CELL.sub(lambda m: m.group(0) + " ", html)
    soup = BeautifulSoup(html, "lxml")
    for t in soup.find_all(["script", "style", "ix:header"]):
        t.decompose()
    return normalize(soup.get_text())


def normalize(t):
    t = t.replace("\xa0", " ").replace(" ", " ").replace(" ", " ").replace("​", "")
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r" ?\n ?", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def doc_text(raw, filename):
    if filename.lower().endswith(".txt"):
        try:
            return normalize(raw.decode("utf-8"))
        except UnicodeDecodeError:
            return normalize(raw.decode("cp1252", errors="replace"))
    return html_to_text(raw)


def find_windows(text, regexes):
    """regexes: {phrase: compiled}. Returns (windows, per-phrase counts). Overlapping windows are merged."""
    spans, counts = [], Counter()
    for phrase, rx in regexes.items():
        for m in rx.finditer(text):
            spans.append((m.start(), m.end(), phrase))
            counts[phrase] += 1
    spans.sort()
    merged = []
    for s, e, p in spans:
        ws, we = max(0, s - WINDOW), min(len(text), e + WINDOW)
        if merged and ws <= merged[-1]["end"]:
            merged[-1]["end"] = max(merged[-1]["end"], we)
            merged[-1]["n_matches"] += 1
        else:
            merged.append({"start": ws, "end": we, "n_matches": 1})
    for w in merged:
        w["text"] = text[w["start"]:w["end"]]
    return merged, counts


# ------------------------------------------------------------------ search command
def cmd_search(args):
    names = load_names()
    codes = args.codes
    for c in codes:
        if c not in names:
            sys.exit(f"code {c} not in {NAMES_CSV}")
    for d in (DOCS, TEXT, SEARCH_CACHE):
        d.mkdir(parents=True, exist_ok=True)
    http = Http()

    docs = {}                      # (accession, filename) -> doc info
    efts_codes = defaultdict(set)  # key -> {code}
    hit_rows, summary = [], {}
    for code in codes:
        code_keys, per_phrase = set(), {}
        for phrase in names[code]:
            total, hits = efts_search(http, phrase, args.start, args.end)
            per_phrase[phrase] = {"total": total, "fetched": len(hits)}
            for h in hits:
                d = hit_to_doc(h)
                key = (d["accession"], d["filename"])
                docs.setdefault(key, d)
                efts_codes[key].add(code)
                code_keys.add(key)
                hit_rows.append({"code": code, "phrase": phrase, **{k: d[k] for k in (
                    "accession", "filename", "filer_cik", "filer_name", "form", "file_date", "period_ending")}})
        summary[code] = {"phrases": per_phrase, "hits_total": sum(v["total"] for v in per_phrase.values()),
                         "unique_docs": len(code_keys), "unique_filers": len({docs[k]["filer_cik"] for k in code_keys}),
                         "unique_filings": len({k[0] for k in code_keys})}
        print(code, json.dumps(summary[code], ensure_ascii=False))

    fields = ["code", "phrase", "accession", "filename", "filer_cik", "filer_name", "form", "file_date", "period_ending"]
    with open(HITS_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(hit_rows, key=lambda r: (r["code"], r["phrase"], r["accession"], r["filename"])))
    print(f"search done: {len(docs)} distinct documents, HTTP status counts so far {dict(http.status)}")
    if args.search_only:
        SUMMARY_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
        return

    regexes = {c: {p: phrase_regex(p) for p in names[c]} for c in codes}
    ordered = sorted(docs.items())
    records, no_text_match = [], []
    for i, (key, d) in enumerate(ordered, 1):
        path = DOCS / doc_key(d)
        if path.exists():
            raw = path.read_bytes()
        else:
            raw = http.get(doc_url(d), "doc")
            if raw is None:
                print(f"[{i}/{len(ordered)}] FAILED {doc_key(d)}", file=sys.stderr)
                d["fetch_failed"] = True
                continue
            path.write_bytes(raw)
            print(f"[{i}/{len(ordered)}] fetched {doc_key(d)} ({len(raw)} bytes)")
        sha = hashlib.sha256(raw).hexdigest()
        tpath = TEXT / (doc_key(d) + ".txt")
        if tpath.exists():
            text = tpath.read_text(encoding="utf-8")
        else:
            text = doc_text(raw, d["filename"])
            tpath.write_text(text, encoding="utf-8")
        for code in codes:
            windows, counts = find_windows(text, regexes[code])
            hit_by_efts = code in efts_codes[key]
            if not windows and not hit_by_efts:
                continue
            if not windows:
                no_text_match.append((code, doc_key(d)))
            records.append({
                "pool_code": code, "filer_cik": d["filer_cik"], "filer_name": d["filer_name"], "form": d["form"],
                "file_date": d["file_date"], "period_ending": d["period_ending"], "accession": d["accession"],
                "filename": d["filename"], "doc_url": doc_url(d), "file_sha256": sha, "text_chars": len(text),
                "efts_hit": hit_by_efts, "phrase_counts": dict(counts), "n_matches": sum(counts.values()),
                "n_windows": len(windows), "windows": windows,
            })
    with open(SNIPPETS, "w", encoding="utf-8", newline="\n") as f:
        for r in sorted(records, key=lambda r: (r["pool_code"], r["filer_cik"], r["accession"], r["filename"])):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary["_run"] = {"documents": len(docs), "records": len(records), "http_status": dict(http.status),
                       "efts_hit_but_no_text_match": no_text_match,
                       "fetch_failed": [doc_key(d) for d in docs.values() if d.get("fetch_failed")]}
    SUMMARY_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"snippets: {len(records)} records -> {SNIPPETS.name}; http status {dict(http.status)}")
    if no_text_match:
        print("WARNING efts hit but no phrase found in converted text:", no_text_match)


# ------------------------------------------------------------------ prepare command
DISC_HEADER = ["disclosure_id", "reporter_id", "direction", "counterparty_raw", "counterparty_id", "is_anonymous",
               "amount", "total_amount", "currency", "share_pct", "disclosure_basis", "fiscal_year", "report_year",
               "announce_date", "rule_version", "table_title", "table_no", "source_type", "source_url", "source_page",
               "snippet", "file_sha256", "extracted_by", "verified", "correction_of", "notes"]
NODES_HEADER = ["node_id", "name", "aliases", "ticker", "market", "country", "listed", "in_pool", "pool_tier",
                "graph_tier", "layer", "same_as"]
ALIAS_HEADER = ["raw_name", "node_id", "method", "confidence", "note"]
EXCHANGE_NAME = {"Nasdaq": "NASDAQ", "NYSE": "NYSE", "CBOE": "CBOE", "OTC": "OTC"}
FILER_OVERRIDE = RAW / "pilot_filer_override.csv"     # cik,node_id,note: filer is an existing node (pool / Taiwan)
STATE_CODES_HTML = RAW / "edgar_state_codes.html"     # https://www.sec.gov/edgar/searchedgar/edgarstatecodes.htm
STATE_CODES_URL = "https://www.sec.gov/edgar/searchedgar/edgarstatecodes.htm"
US_STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())
# EDGAR code name (upper case) -> ISO alpha-2; names ending in ', CANADA' -> CA
EDGAR_NAME_ISO = {"TAIWAN": "TW", "CAYMAN ISLANDS": "KY", "HONG KONG": "HK", "NETHERLANDS": "NL", "FRANCE": "FR",
                  "ISRAEL": "IL", "UNITED KINGDOM": "GB", "BERMUDA": "BM", "CHINA": "CN", "JAPAN": "JP",
                  "KOREA, REPUBLIC OF": "KR", "SINGAPORE": "SG", "GERMANY": "DE", "IRELAND": "IE",
                  "SWITZERLAND": "CH", "BRITISH VIRGIN ISLANDS": "VG"}
# used only when the filer has no EDGAR business-address code (free-text business location of its filing header)
LOCATION_ISO = {"Taiwan": "TW", "Taichung City": "TW", "Nanshan District, Shenzhen": "CN", "Nanshan": "CN", "Jerusalem": "IL"}


def collapse(s):
    return re.sub(r"\s+", " ", s).strip()


def fiscal_year(period_ending, file_date):
    """Year of period_ending; a 52/53-week year ending Jan 1-7 belongs to the previous calendar year.
    Without period_ending: Jan-Jun filings -> year before file_date, else file_date year."""
    if period_ending:
        y, m, d = (int(x) for x in period_ending.split("-"))
        return str(y - 1 if (m == 1 and d <= 7) else y)
    y, m = int(file_date[:4]), int(file_date[5:7])
    return str(y - 1 if m <= 6 else y)


def edgar_code_iso(http):
    if not STATE_CODES_HTML.exists():
        body = http.get(STATE_CODES_URL, "statecodes")
        if body is None:
            sys.exit("cannot fetch EDGAR state codes")
        STATE_CODES_HTML.write_bytes(body)
    soup = BeautifulSoup(STATE_CODES_HTML.read_bytes(), "lxml")
    iso = {}
    for tr in soup.find_all("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
        if len(cells) >= 2:
            code, name = cells[0], cells[1].upper()
            if code in US_STATES:
                iso[code] = "US"
            elif name.endswith(", CANADA"):
                iso[code] = "CA"
            elif name in EDGAR_NAME_ISO:
                iso[code] = EDGAR_NAME_ISO[name]
    return iso


def filer_meta():
    """cik -> (biz_states, inc_states, biz_locations) from the cached EFTS responses."""
    meta = {}
    for f in SEARCH_CACHE.glob("*.json"):
        for h in json.loads(f.read_text(encoding="utf-8"))["hits"]["hits"]:
            s = h["_source"]
            meta[str(int(s["ciks"][0]))] = (s.get("biz_states") or [], s.get("inc_states") or [], s.get("biz_locations") or [])
    return meta


def snippet_150(key, name):
    """verbatim snippet of at most 150 chars that still contains the counterparty name"""
    if len(key) <= 150:
        return key
    end = key.find(name) + len(name)
    start = max(0, end - 150)
    if start > 0 and key[start - 1] != " ":
        nxt = key.find(" ", start)
        start = nxt + 1 if 0 <= nxt < end - len(name) else start
    return key[start:start + 150].strip()


def cmd_prepare(args):
    classified = list(csv.DictReader(open(CLASSIFIED, encoding="utf-8", newline="")))
    snippets = {}
    for line in open(SNIPPETS, encoding="utf-8"):
        r = json.loads(line)
        snippets[(r["doc_url"], r["pool_code"])] = r
    nodes = list(csv.DictReader(open(ROOT / "nodes.csv", encoding="utf-8", newline="")))
    node_ids = {n["node_id"] for n in nodes}
    alias = {r["raw_name"]: r["node_id"] for r in csv.DictReader(open(ROOT / "ref" / "alias.csv", encoding="utf-8", newline=""))}
    pool_name = {n["node_id"]: n["name"] for n in nodes if n["in_pool"] == "Y"}
    override = {}
    if FILER_OVERRIDE.exists():
        override = {r["cik"]: r["node_id"] for r in csv.DictReader(open(FILER_OVERRIDE, encoding="utf-8", newline=""))}
        for cik, nid in override.items():
            if nid not in node_ids:
                sys.exit(f"override {cik} -> {nid}: node missing from nodes.csv")

    http = Http() if (not TICKERS_JSON.exists() or not STATE_CODES_HTML.exists()) else None
    if not TICKERS_JSON.exists():
        body = http.get(TICKERS_URL, "tickers")
        if body is None:
            sys.exit("cannot fetch company_tickers_exchange.json")
        TICKERS_JSON.write_bytes(body)
    tj = json.loads(TICKERS_JSON.read_text(encoding="utf-8"))
    idx = {c: i for i, c in enumerate(tj["fields"])}
    by_cik = defaultdict(list)
    for row in tj["data"]:
        by_cik[str(row[idx["cik"]])].append(row)
    iso = edgar_code_iso(http)
    meta = filer_meta()

    # one row per (filer cik, fiscal year, pool code, direction); evidence B beats C, original beats amendment
    chosen, problems = {}, []
    for r in classified:
        if r["label"] not in ("pool_is_supplier", "pool_is_customer") or r["evidence"] not in ("B", "C"):
            continue
        sn = snippets.get((r["doc_url"], r["pool_code"]))
        if sn is None:
            problems.append(f"no snippet record for {r['doc_url']} {r['pool_code']}")
            continue
        if len(r["key_sentence"]) > 200:
            problems.append(f"key_sentence > 200 chars: {r['doc_url']} {r['pool_code']}")
        text = (TEXT / (sn["accession"].replace("-", "") + "__" + sn["filename"] + ".txt")).read_text(encoding="utf-8")
        if collapse(r["key_sentence"]) not in collapse(text):
            problems.append(f"key_sentence NOT verbatim: {r['doc_url']} {r['pool_code']}: {r['key_sentence'][:60]!r}")
            continue
        direction = "purchase_supplier" if r["label"] == "pool_is_supplier" else "sales_customer"
        fy = fiscal_year(sn["period_ending"], sn["file_date"])
        k = (sn["filer_cik"], fy, r["pool_code"], direction)
        rank = (r["evidence"] == "B", sn["form"] in ("10-K", "20-F"))
        if k not in chosen or rank > chosen[k][2]:
            chosen[k] = (r, sn, rank, fy)

    new_nodes, new_alias, disc, skipped_alias = {}, {}, [], []
    for k in sorted(chosen, key=lambda k: (chosen[k][1]["filer_cik"], k[1], k[2], k[3])):
        r, sn, _, fy = chosen[k]
        cik, pool_code, direction = sn["filer_cik"], r["pool_code"], k[3]
        rows = by_cik.get(cik, [])
        if cik in override:
            reporter = override[cik]
        elif rows and rows[0][idx["ticker"]] and EXCHANGE_NAME.get(rows[0][idx["exchange"]]):
            tk, ex = rows[0][idx["ticker"]], EXCHANGE_NAME[rows[0][idx["exchange"]]]
            reporter = f"{ex}:{tk}"
            if reporter not in node_ids and reporter not in new_nodes:
                new_nodes[reporter] = {"node_id": reporter, "name": rows[0][idx["name"]], "aliases": "", "ticker": tk,
                                       "market": ex, "country": "", "listed": "Y", "in_pool": "N", "pool_tier": "",
                                       "graph_tier": "T2", "layer": "", "same_as": "", "_cik": cik}
        else:
            reporter = f"ext_sec_{cik}"
            if reporter not in node_ids and reporter not in new_nodes:
                new_nodes[reporter] = {"node_id": reporter, "name": sn["filer_name"], "aliases": "", "ticker": "",
                                       "market": "", "country": "", "listed": "unknown", "in_pool": "N", "pool_tier": "",
                                       "graph_tier": "T2", "layer": "", "same_as": "", "_cik": cik}
        printed = re.search(r"printed=([^;]+)", r["note"])
        raw_name = printed.group(1).strip() if printed else None
        if raw_name is None or raw_name not in r["key_sentence"]:
            problems.append(f"printed name missing or not in key_sentence: {r['doc_url']} {pool_code}")
            continue
        if raw_name in alias:
            if alias[raw_name] != pool_code:
                problems.append(f"alias conflict {raw_name!r}: existing {alias[raw_name]} vs {pool_code}")
            else:
                skipped_alias.append(raw_name)
        elif raw_name not in new_alias:
            medium = "alias=medium" in r["note"]
            new_alias[raw_name] = {"raw_name": raw_name, "node_id": pool_code, "method": "edgar_query",
                                   "confidence": "medium" if medium else "high",
                                   "note": f"{pool_name.get(pool_code, '')} (SEC full-text query)" +
                                           ("; group/subsidiary name printed, not the listed parent's own name" if medium else "")}
        form = sn["form"]
        stype = "10-K" if form.startswith("10-K") else "20-F"
        notes = f"label={r['label']};evidence={r['evidence']}" + (f";form={form}" if form != stype else "")
        disc.append({
            "disclosure_id": "", "reporter_id": reporter, "direction": direction, "counterparty_raw": raw_name,
            "counterparty_id": pool_code, "is_anonymous": "N", "amount": "", "total_amount": "", "currency": "",
            "share_pct": "", "disclosure_basis": "narrative", "fiscal_year": fy, "report_year": fy,
            "announce_date": sn["file_date"], "rule_version": "", "table_title": "", "table_no": "",
            "source_type": stype, "source_url": sn["doc_url"], "source_page": "",
            "snippet": snippet_150(collapse(r["key_sentence"]), raw_name), "file_sha256": sn["file_sha256"],
            "extracted_by": EXTRACTED_BY, "verified": "none", "correction_of": "", "notes": notes,
        })

    # country of the new nodes: EDGAR business-address code of the filer (fallback: header location text, then incorporation code)
    for n in new_nodes.values():
        biz, inc, loc = meta.get(n.pop("_cik"), ([], [], []))
        country = ""
        if biz and biz[0] in iso:
            country = iso[biz[0]]
        elif loc and loc[0] in LOCATION_ISO:
            country = LOCATION_ISO[loc[0]]
        elif inc and inc[0] in iso:
            country = iso[inc[0]]
        if not country:
            problems.append(f"country unresolved for {n['node_id']} biz={biz} inc={inc} loc={loc}")
        n["country"] = country
        if country == "TW":
            n["graph_tier"] = "T1"  # nodes.csv definition: T1 = Taiwan, not in pool

    # line endings follow the real files: disclosures.csv is CRLF, nodes.csv / alias.csv are LF
    for path, header, items, eol in ((OUT_DISC, DISC_HEADER, disc, "\r\n"),
                                     (OUT_NODES, NODES_HEADER, list(new_nodes.values()), "\n"),
                                     (OUT_ALIAS, ALIAS_HEADER, list(new_alias.values()), "\n")):
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=header, lineterminator=eol)
            w.writeheader()
            w.writerows(items)
    print(f"disclosure rows {len(disc)}; new nodes {len(new_nodes)}; new alias {len(new_alias)}; alias already present {sorted(set(skipped_alias))}")
    for p in problems:
        print("PROBLEM:", p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("codes", nargs="+")
    s.add_argument("--start", default="2025-06-01")
    s.add_argument("--end", default="2026-10-13")
    s.add_argument("--search-only", action="store_true")
    s.set_defaults(fn=cmd_search)
    p = sub.add_parser("prepare")
    p.set_defaults(fn=cmd_prepare)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
