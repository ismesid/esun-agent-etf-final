"""relations/overseas S2-history: SEC EDGAR full-text search for Taiwan listed companies in 10-K / 20-F.

Copied and extended from scripts/edgar_search.py (that file is not modified).

Run from TZZ/圖譜資料 with  python -I -X utf8 scripts/relations/overseas_edgar.py <cmd>

  count     one EFTS request per phrase in relations/overseas/name_table.csv (search=Y) -> hit totals
  search    page through all EFTS hits for every phrase                 -> raw/overseas/edgar/hits.csv
  fetch     download each distinct hit document once, convert to text (gzip cache), cut out every
            sentence that contains a name phrase                         -> raw/overseas/edgar/mentions.jsonl
  units     de-duplicate mentions into classification units (same filer + same normalized sentence
            + same Taiwan company = one unit, repeated filings propagate)  -> raw/overseas/edgar/units.jsonl
  filings   download EDGAR submissions JSON for every filer that has a supply mention, to find the
            next annual report (valid_to)                                -> raw/overseas/edgar/submissions/

SEC: User-Agent read from raw/sec_user_agent.txt at runtime (never printed / written), <= 4 requests/s,
403 stops the run.  Every response is cached; re-runs do not re-download.
"""
import argparse
import csv
import gzip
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

ROOT = Path(__file__).resolve().parents[2]  # TZZ/圖譜資料
RAW = ROOT / "raw" / "overseas" / "edgar"
SEARCH_CACHE, DOCS_TXT, SUBMISSIONS = RAW / "search", RAW / "text", RAW / "submissions"
UA_FILE = ROOT / "raw" / "sec_user_agent.txt"
NAME_TABLE = ROOT / "relations" / "overseas" / "name_table.csv"
FETCH_LOG = RAW / "fetch_log.csv"
HITS_CSV = RAW / "hits.csv"
COUNTS_CSV = RAW / "phrase_counts.csv"
MENTIONS = RAW / "mentions.jsonl"
UNITS = RAW / "units.jsonl"
DOC_INDEX = RAW / "doc_index.csv"

EFTS = "https://efts.sec.gov/LATEST/search-index"
MIN_INTERVAL = 0.26  # < 4 requests / second
FORMS = "10-K,20-F"
START, END = "2012-01-01", "2024-12-31"


# ------------------------------------------------------------------ HTTP (same policy as edgar_search.py)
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
        for attempt in range(1, 6):
            wait = MIN_INTERVAL - (time.monotonic() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                r = self.s.get(url, params=params, timeout=120)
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
                sys.exit(f"HTTP 403 from SEC ({kind}): stopping, no workaround. url={full}")
            if status == 404:
                return None
            time.sleep(5 * attempt)
        return None


# ------------------------------------------------------------------ names
def load_names(search_only=True):
    """search=Y: EFTS query + text match; R: text match only (too ambiguous for EFTS); N: disambiguation only"""
    rows = list(csv.DictReader(open(NAME_TABLE, encoding="utf-8", newline="")))
    ok = ("Y",) if search_only else ("Y", "R")
    return [r for r in rows if r["search"] in ok]


def phrase_regex(phrase):
    body = r"\s+".join(re.escape(w) for w in phrase.split())
    # case-sensitive for all-caps abbreviations (UMC, TSMC, ASUS ...), insensitive otherwise
    flags = 0 if (phrase.isupper() and len(phrase) <= 6) else re.I
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", flags)


# ------------------------------------------------------------------ EFTS
def efts_page(http, phrase, offset, forms=FORMS, start=START, end=END):
    params = {"q": f'"{phrase}"', "forms": forms, "dateRange": "custom", "startdt": start, "enddt": end,
              "from": offset}
    key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]
    cache = SEARCH_CACHE / f"{key}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    body = http.get(EFTS, "search", params=params)
    if body is None:
        sys.exit(f"search failed for {phrase!r} offset {offset}")
    data = json.loads(body)
    SEARCH_CACHE.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def efts_all(http, phrase, **kw):
    hits, offset = [], 0
    while True:
        data = efts_page(http, phrase, offset, **kw)
        total = data["hits"]["total"]["value"]
        page = data["hits"]["hits"]
        hits.extend(page)
        offset += len(page)
        if not page or offset >= total or offset >= 10000:
            break
    return total, hits


def parse_display_name(dn):
    m = re.match(r"^(.*?)\s{2,}(?:\(([^)]*)\)\s+)?\(CIK (\d+)\)\s*$", dn)
    if m:
        return m.group(1).strip(), (m.group(2) or "").strip()
    return dn.strip(), ""


def hit_to_doc(h):
    s = h["_source"]
    adsh, filename = h["_id"].split(":", 1)
    cik = str(int(s["ciks"][0]))
    name, tickers = parse_display_name(s["display_names"][0])
    return {"accession": adsh, "filename": filename, "filer_cik": cik, "filer_name": name,
            "display_tickers": tickers, "form": s.get("form") or s.get("file_type") or "",
            "root_form": ";".join(s.get("root_forms") or []), "file_type": s.get("file_type") or "",
            "file_date": s["file_date"], "period_ending": s.get("period_ending") or "",
            "biz_locations": ";".join(s.get("biz_locations") or []), "sics": ";".join(s.get("sics") or [])}


def doc_url(d):
    return f"https://www.sec.gov/Archives/edgar/data/{d['filer_cik']}/{d['accession'].replace('-', '')}/{d['filename']}"


def doc_key(d):
    return f"{d['accession'].replace('-', '')}__{d['filename']}"


def cmd_count(args):
    http = Http()
    out = []
    for r in load_names():
        data = efts_page(http, r["phrase"], 0)
        tot = data["hits"]["total"]["value"]
        rel = data["hits"]["total"].get("relation", "eq")
        out.append({"code": r["code"], "phrase": r["phrase"], "total": tot, "relation": rel})
        print(r["code"], r["phrase"], tot, rel, flush=True)
    with open(COUNTS_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["code", "phrase", "total", "relation"], lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print("http", dict(http.status))


HIT_FIELDS = ["code", "phrase", "accession", "filename", "filer_cik", "filer_name", "display_tickers", "form",
              "root_form", "file_type", "file_date", "period_ending", "biz_locations", "sics"]


HITS_EXTRA = RAW / "hits_extra.csv"   # supplementary search (S-1/F-1/10-Q/S-4/F-4/424B4) for still-uncovered codes


def all_hits():
    rows = list(csv.DictReader(open(HITS_CSV, encoding="utf-8", newline="")))
    if HITS_EXTRA.exists():
        rows += list(csv.DictReader(open(HITS_EXTRA, encoding="utf-8", newline="")))
    return rows


def cmd_search(args):
    http = Http()
    rows = []
    for r in load_names():
        if args.codes and r["code"] not in args.codes:
            continue
        total, hits = efts_all(http, r["phrase"], forms=args.forms)
        print(r["code"], r["phrase"], total, len(hits), flush=True)
        for h in hits:
            d = hit_to_doc(h)
            rows.append({"code": r["code"], "phrase": r["phrase"], **{k: d[k] for k in HIT_FIELDS[2:]}})
    rows.sort(key=lambda x: (x["code"], x["phrase"], x["accession"], x["filename"]))
    out = HITS_EXTRA if args.extra else HITS_CSV
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HIT_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"hits rows {len(rows)}; distinct docs {len({(x['accession'], x['filename']) for x in rows})}; http {dict(http.status)}")


# ------------------------------------------------------------------ html -> text
_BLOCK = re.compile(r"(?i)</(?:p|div|tr|li|ul|ol|h[1-6]|table|section|article|blockquote|title)\s*>|<br\s*/?>|<hr\s*/?>")
_CELL = re.compile(r"(?i)</t[dh]\s*>")


def normalize(t):
    t = t.replace("\xa0", " ").replace(" ", " ").replace(" ", " ").replace("​", "")
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.replace("–", "-").replace("—", "-").replace("‑", "-")
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r" ?\n ?", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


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


def doc_text(raw, filename):
    if filename.lower().endswith((".txt",)):
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            s = raw.decode("cp1252", errors="replace")
        if re.search(r"(?i)<(html|p|div|table)\b", s[:20000]):
            return html_to_text(raw)
        return normalize(s)
    return html_to_text(raw)


# ------------------------------------------------------------------ sentence cutting
_ABBR = r"(?:Co|Corp|Inc|Ltd|No|Nos|Mr|Ms|Dr|U\.S|e\.g|i\.e|vs|approx|Jr|St|Bros|L\.P|N\.V|S\.A|Mfg|Ind|Int'l|Intl|Tech)"
_SENT_END = re.compile(r"(?<=[.!?;])\s+(?=[A-Z(\"'])|\n")


def sentence_spans(text, a, b):
    """span of the sentence(s) containing [a,b); stops at newline or sentence end; max ~900 chars."""
    lo = max(0, a - 900)
    left = text[lo:a]
    s = lo
    for m in _SENT_END.finditer(left):
        cut = m.end()
        prev = left[:m.start()]
        if re.search(_ABBR + r"\.$", prev) and "\n" not in m.group(0):
            continue
        s = lo + cut
    hi = min(len(text), b + 900)
    right = text[b:hi]
    e = hi
    for m in _SENT_END.finditer(right):
        prev = right[:m.start()]
        if re.search(_ABBR + r"\.$", prev) and "\n" not in m.group(0):
            continue
        e = b + m.start()
        break
    return s, e


def norm_key(s):
    s = re.sub(r"\d{4}", "#", s)          # years change every filing
    s = re.sub(r"\d+(\.\d+)?", "#", s)
    s = re.sub(r"[^A-Za-z#%]+", " ", s).lower().strip()
    return s


EXCLUDE_SIC = {"6189"}                       # asset-backed securities trusts
EXCLUDE_TYPES = re.compile(r"^EX-(33|34|35)(\.|$)")  # ABS servicing-criteria reports


def excluded(h):
    return h["sics"] in EXCLUDE_SIC or bool(EXCLUDE_TYPES.match(h["file_type"]))


_REGEXES = None


def _regexes():
    global _REGEXES
    if _REGEXES is None:
        _REGEXES = {(r["code"], r["phrase"]): phrase_regex(r["phrase"]) for r in load_names(search_only=False)}
    return _REGEXES


def extract_mentions(text, d, dk):
    """every phrase of every code (not only the code that produced the hit) -> sentence records"""
    spans = []
    low = re.sub(r"\s+", " ", text.lower())
    for (code, phrase), rx in _regexes().items():
        if phrase.lower() not in low:  # cheap pre-filter before the slow regex
            continue
        for m in rx.finditer(text):
            spans.append((m.start(), m.end(), code, phrase, m.group(0)))
    seen, out = set(), []
    for a, b, code, phrase, printed in sorted(spans):
        s, e = sentence_spans(text, a, b)
        if (s, e, code) in seen:
            continue
        seen.add((s, e, code))
        sent = text[s:e].strip()
        ctx_a, ctx_b = max(0, s - 400), min(len(text), e + 250)
        out.append({
            "doc_key": dk, "accession": d["accession"], "filename": d["filename"], "filer_cik": d["filer_cik"],
            "filer_name": d["filer_name"], "display_tickers": d["display_tickers"], "form": d["form"],
            "root_form": d["root_form"], "file_type": d["file_type"], "file_date": d["file_date"],
            "period_ending": d["period_ending"], "code": code, "phrase": phrase, "printed": printed,
            "offset": a, "sentence": sent[:1500], "context": text[ctx_a:ctx_b]})
    return out


def _work(job):
    """runs in a worker process: raw bytes (or cached text) -> text cache + mentions"""
    d, dk, raw = job
    tpath = DOCS_TXT / (dk + ".txt.gz")
    if raw is None:
        text = gzip.decompress(tpath.read_bytes()).decode("utf-8")
    else:
        text = doc_text(raw, d["filename"])
        tpath.write_bytes(gzip.compress(text.encode("utf-8"), 6))
        (DOCS_TXT / (dk + ".sha256")).write_text(hashlib.sha256(raw).hexdigest())
    return dk, len(text), extract_mentions(text, d, dk)


def cmd_fetch(args):
    from concurrent.futures import ProcessPoolExecutor
    hits = all_hits()
    docs = {}
    for h in hits:
        if excluded(h):
            continue
        docs.setdefault((h["accession"], h["filename"]), h)
    keys = sorted(docs, key=lambda k: docs[k]["file_date"])
    if args.limit:
        keys = keys[:args.limit]
    DOCS_TXT.mkdir(parents=True, exist_ok=True)
    done_docs = set()
    if MENTIONS.exists() and not args.rebuild:
        done_docs = {json.loads(line)["doc_key"] for line in open(MENTIONS, encoding="utf-8")}
    done_file = RAW / "mentions_done.txt"   # docs already scanned (including those with 0 mentions)
    if done_file.exists() and not args.rebuild:
        done_docs |= set(done_file.read_text(encoding="utf-8").split())
    http, n_new, failed, pending = None, 0, [], []
    with open(MENTIONS, "w" if args.rebuild else "a", encoding="utf-8", newline="\n") as out, \
            open(done_file, "w" if args.rebuild else "a", encoding="utf-8") as done, \
            ProcessPoolExecutor(max_workers=args.workers) as pool:
        def drain(block):
            while pending and (block or pending[0].done()):
                dk, n, recs = pending.pop(0).result()
                for r in recs:
                    out.write(json.dumps(r, ensure_ascii=False) + "\n")
                done.write(dk + "\n")
                out.flush(); done.flush()
        for i, k in enumerate(keys, 1):
            d = docs[k]
            dk = doc_key(d)
            if dk in done_docs:
                continue
            raw = None
            if not (DOCS_TXT / (dk + ".txt.gz")).exists():
                if http is None:
                    http = Http()
                raw = http.get(doc_url(d), "doc")
                if raw is None:
                    failed.append(dk)
                    print(f"[{i}/{len(keys)}] FAILED {dk}", file=sys.stderr)
                    continue
                n_new += 1
                if n_new % 100 == 0:
                    print(f"[{i}/{len(keys)}] fetched {n_new} new docs; http {dict(http.status)}", flush=True)
            pending.append(pool.submit(_work, (d, dk, raw)))
            while len(pending) > args.workers * 3:
                drain(True) if not pending[0].done() else drain(False)
            drain(False)
        drain(True)
    # document index (all kept docs, cached text length + sha256)
    idx_rows = []
    for k in keys:
        d = docs[k]
        dk = doc_key(d)
        sp = DOCS_TXT / (dk + ".sha256")
        idx_rows.append({**{f: d[f] for f in HIT_FIELDS[2:]}, "doc_key": dk,
                         "cached": (DOCS_TXT / (dk + ".txt.gz")).exists(),
                         "sha256": sp.read_text().strip() if sp.exists() else ""})
    with open(DOC_INDEX, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HIT_FIELDS[2:] + ["doc_key", "cached", "sha256"], lineterminator="\n")
        w.writeheader()
        w.writerows(idx_rows)
    print(f"docs {len(keys)}; newly fetched {n_new}; failed {len(failed)} {failed[:10]}; http {dict(http.status) if http else {}}")


# ------------------------------------------------------------------ units
# exhibits that never carry supply relations (subsidiary lists, consents, certifications, articles, codes)
SKIP_EXHIBIT_ALWAYS = re.compile(r"^EX-(21|23|31|32|3|97|101|104)(\.|$)")
SKIP_EXHIBIT_20F = re.compile(r"^EX-(1|8|11|12|13|15)(\.|$)")   # 20-F exhibit numbering
STRONG_SUPPLY = re.compile(
    r"suppl|vendor|manufactur|foundr|fabricat|wafer|assembl|packag|subcontract|outsourc|\bODMs?\b|\bOEMs?\b|"
    r"\bEMS\b|customer|client|sales to|sold to|sells? to|selling to|purchas|procur|sourc|distribut|accounted for|"
    r"made by|produced by|built by|produce[sd]? (?:our|the)|build[s]? (?:our|the)|provide[sd]? (?:us|our)|order",
    re.I)
OTHER_REL = re.compile(r"licens|partner|agreement|contract|joint venture|alliance|collaborat|invest|acqui|merg", re.I)
COMPETITOR = re.compile(r"compet", re.I)
LITIGATION = re.compile(r"lawsuit|litigation|complaint|plaintiff|defendant|\bcourt\b|indict|antitrust|class action|"
                        r"infring|\bITC\b|jury|verdict|subpoena|guilty|conspiracy|price[- ]fixing|arbitration", re.I)


# ambiguous short phrases: the whole document must also contain this pattern, otherwise the hit is another entity
# (e.g. "SPIL" = Sun Pharmaceutical Industries Ltd. in pharma filings; "PSMC" in mortgage trusts)
AMBIG_REQUIRE = {
    "SPIL": r"Siliconware", "PSMC": r"Powerchip", "UMC": r"United Microelectronics|foundr",
    "KYEC": r"King Yuan", "ASUS": r"ASUSTeK|notebook|motherboard", "A-DATA": r"Taiwan",
    "MPI Corporation": r"probe card|Taiwan", "Longwell": r"Taiwan", "Lotes": r"Taiwan|connector|socket",
    "Wiselink": r"Taiwan", "First Commercial Bank": r"Taiwan", "Fubon": r"Taiwan",
    "Yuanta": r"Taiwan", "CTBC": r"Taiwan|Chinatrust", "Compal": r"Compal Electronics|Taiwan",
    "Simplo": r"Taiwan", "Delta Networks": r"Taiwan|Delta Electronics", "Hon Precision": r"Taiwan",
    "Caliway": r"Taiwan", "Center Laboratories": r"Taiwan", "Wafer Works": r"Taiwan",
    "Cloud Network Technology": r"Hon Hai|Foxconn", "Taiwan Cooperative": r"Taiwan Cooperative (Bank|Financial)",
    "E Ink": r"E Ink Holdings|Taiwan|electrophoretic|e-paper|ePaper", "Chenbro": r"Taiwan",
    "Advantech": r"Taiwan", "Phison": r"Taiwan|NAND|flash", "Realtek": r"Taiwan|Realtek Semiconductor",
}
_AMBIG_RX = {k: (phrase_regex(k), re.compile(v, re.I)) for k, v in AMBIG_REQUIRE.items()}
_DOC_CACHE = {}


def ambiguous_miss(m):
    """True if the mention came from an ambiguous phrase and the document lacks the confirming pattern"""
    if m["phrase"] not in _AMBIG_RX:
        return False
    key = (m["doc_key"], m["phrase"])
    if key not in _DOC_CACHE:
        text = gzip.decompress((DOCS_TXT / (m["doc_key"] + ".txt.gz")).read_bytes()).decode("utf-8")
        _DOC_CACHE[key] = _AMBIG_RX[m["phrase"]][1].search(text) is None
    return _DOC_CACHE[key]


def supply_score(text):
    s = len(STRONG_SUPPLY.findall(text))
    if re.search(r"\d+(\.\d+)?\s*%|percent", text) and re.search(r"accounted|of (our )?(total |net )?(sales|revenue|purchases)", text, re.I):
        s += 3
    s -= 2 * bool(COMPETITOR.search(text)) + 2 * bool(LITIGATION.search(text))
    return s


def filer_self_codes():
    """filer CIK -> set of codes whose own phrases match the filer's name (self-mentions are dropped)"""
    rx = {(r["code"], r["phrase"]): phrase_regex(r["phrase"]) for r in load_names(search_only=False)}
    out = defaultdict(set)
    for line in open(MENTIONS, encoding="utf-8"):
        m = json.loads(line)
        cik = m["filer_cik"]
        if cik in out:
            continue
        out[cik] = {c for (c, p), r in rx.items() if re.search(r.pattern, m["filer_name"], re.I)}
    return out


def rule_label(u):
    ft = u["file_type"]
    root20f = u["form"].startswith("20-F") or "20-F" in u.get("root_form", "")
    if SKIP_EXHIBIT_ALWAYS.match(ft) or (root20f and SKIP_EXHIBIT_20F.match(ft)):
        return "skip_exhibit"
    text = u["sentence"]
    if STRONG_SUPPLY.search(text):
        return ""
    if LITIGATION.search(text):
        return "rule_litigation"
    if COMPETITOR.search(text):
        return "rule_competitor"
    if OTHER_REL.search(text):
        return ""
    return "rule_other"


def cmd_units(args):
    """One unit per (filer_cik, code, normalized sentence); identical sentences in later filings of the same
    filer are occurrences of the same unit.  Adds rule_label: self / skip_exhibit / rule_* or '' (needs LLM)."""
    selfmap = filer_self_codes()
    units = {}
    for line in open(MENTIONS, encoding="utf-8"):
        m = json.loads(line)
        if m["code"] in selfmap[m["filer_cik"]]:
            continue
        k = (m["filer_cik"], m["code"], norm_key(m["sentence"]))
        u = units.get(k)
        occ = {"doc_key": m["doc_key"], "accession": m["accession"], "file_date": m["file_date"],
               "form": m["form"], "file_type": m["file_type"], "printed": m["printed"]}
        if u is None:
            units[k] = {"filer_cik": m["filer_cik"], "filer_name": m["filer_name"], "code": m["code"],
                        "printed": m["printed"], "sentence": m["sentence"], "context": m["context"],
                        "rep_doc": m["doc_key"], "rep_date": m["file_date"], "form": m["form"],
                        "root_form": m["root_form"], "file_type": m["file_type"], "occ": [occ],
                        "ambig_miss": ambiguous_miss(m)}
        else:
            if all(o["doc_key"] != occ["doc_key"] for o in u["occ"]):
                u["occ"].append(occ)
            if m["file_date"] > u["rep_date"]:  # keep the latest wording as the representative text
                u.update({"sentence": m["sentence"], "context": m["context"], "rep_doc": m["doc_key"],
                          "rep_date": m["file_date"], "printed": m["printed"], "form": m["form"],
                          "root_form": m["root_form"], "file_type": m["file_type"]})
    for k, u in units.items():   # stable id: hash of (filer, code, normalized sentence)
        u["unit_id"] = "U" + hashlib.sha1("|".join(k).encode("utf-8")).hexdigest()[:10]
    out = sorted(units.values(), key=lambda u: (u["code"], u["filer_cik"], u["rep_date"]))
    for u in out:
        u["rule_label"] = rule_label(u)
        if not u["rule_label"] and u.get("ambig_miss"):
            u["rule_label"] = "rule_ambiguous_name"
        u["score"] = supply_score(u["sentence"])
    with open(UNITS, "w", encoding="utf-8", newline="\n") as f:
        for u in out:
            f.write(json.dumps(u, ensure_ascii=False) + "\n")
    c = Counter(u["rule_label"] or "llm" for u in out)
    print(f"mentions -> units {len(out)}; rule labels {dict(c)}")
    llm = [u for u in out if not u["rule_label"]]
    print("llm units by code (top 25):", Counter(u["code"] for u in llm).most_common(25))
    print("llm units filers:", len({u["filer_cik"] for u in llm}), "occurrences:", sum(len(u["occ"]) for u in llm))


BATCHES = RAW / "batches"
CLASSIFIED = RAW / "classified"
POSITIVE = {"supplier", "foundry", "customer"}
CLASS_FIELDS = ["unit_id", "label", "tw_role", "evidence", "share_pct", "share_basis", "printed_name",
                "key_sentence", "note"]


def classified_units():
    """unit_id -> classification row, from every CSV the classifier agents wrote in raw/overseas/edgar/classified/"""
    out = {}
    for p in sorted(CLASSIFIED.glob("*.csv")):
        for r in csv.DictReader(open(p, encoding="utf-8", newline="")):
            if r.get("unit_id"):
                out[r["unit_id"]] = r
    for p in sorted(CLASSIFIED.glob("*.jsonl")):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line:
                r = json.loads(line)
                if r.get("unit_id"):
                    out[r["unit_id"]] = {k: ("" if r.get(k) is None else str(r.get(k))) for k in CLASS_FIELDS}
    return out


def cmd_batches(args):
    """write LLM classification batches (compact) -> raw/overseas/edgar/batches/batch_NNN.jsonl"""
    nd = {r["code"]: r for r in csv.DictReader(open(ROOT / "ref" / "name_dict.csv", encoding="utf-8", newline=""))}
    en = defaultdict(list)
    for r in load_names(search_only=False):
        en[r["code"]].append(r["phrase"])
    units = [json.loads(l) for l in open(UNITS, encoding="utf-8")]
    done = classified_units()
    groups = defaultdict(list)
    for u in units:
        if not u["rule_label"] and u["unit_id"] not in done:
            groups[(u["filer_cik"], u["code"])].append(u)
    # filings already covered by a positive classification (round >= 2 only fills the gaps)
    covered = defaultdict(set)
    for u in units:
        c = done.get(u["unit_id"])
        if c and c["label"] in POSITIVE:
            covered[(u["filer_cik"], u["code"])] |= {o["accession"] for o in u["occ"]}
    todo = []
    for g, us in groups.items():
        cov = set(covered[g])
        allf = {o["accession"] for u in us for o in u["occ"]}
        if args.round >= 2:
            us = [u for u in us if u["score"] > 0]
        # greedy cover of the group's filings, most supply-like sentence first
        for u in sorted(us, key=lambda u: (-u["score"], -len(u["occ"]), u["unit_id"])):
            acc = {o["accession"] for o in u["occ"]}
            if acc - cov:
                todo.append(u)
                cov |= acc
            if allf <= cov:
                break
    BATCHES.mkdir(parents=True, exist_ok=True)
    prefix = f"r{args.round}_batch_"
    for old in BATCHES.glob(prefix + "*.jsonl"):
        old.unlink()
    # keep one filer's units together, so the classifier sees consistent wording
    todo.sort(key=lambda u: (u["filer_cik"], u["code"], u["rep_date"]))
    batch, n = [], 0
    def flush():
        nonlocal batch, n
        if batch:
            n += 1
            with open(BATCHES / f"{prefix}{n:03d}.jsonl", "w", encoding="utf-8", newline="\n") as f:
                for x in batch:
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
            batch = []
    for u in todo:
        ctx = u["context"]
        i = ctx.find(u["sentence"][:80])
        if i >= 0:  # trim context to ~350 chars before and ~200 after the sentence
            ctx = ctx[max(0, i - 350): i + len(u["sentence"]) + 200]
        batch.append({"unit_id": u["unit_id"], "filer": u["filer_name"], "doc": u["file_type"] or u["form"],
                      "date": u["rep_date"], "tw_code": u["code"],
                      "tw_name": f"{nd.get(u['code'], {}).get('name_short', '')} / {'; '.join(en[u['code']][:3])}",
                      "printed": u["printed"], "sentence": u["sentence"][:900], "context": ctx[:1500]})
        if len(batch) >= args.size:
            flush()
    flush()
    print(f"{len(todo)} units -> {n} batches of <= {args.size}")


# ------------------------------------------------------------------ submissions (valid_to)
def cmd_filings(args):
    ciks = sorted({c for c in args.ciks}) if args.ciks else None
    if ciks is None:
        ciks = sorted({json.loads(l)["filer_cik"] for l in open(args.from_file, encoding="utf-8")})
    SUBMISSIONS.mkdir(parents=True, exist_ok=True)
    http = None
    tick = RAW / "company_tickers_exchange.json"
    if not tick.exists():
        http = Http()
        body = http.get("https://www.sec.gov/files/company_tickers_exchange.json", "tickers")
        if body:
            tick.write_bytes(body)
    for cik in ciks:
        p = SUBMISSIONS / f"CIK{int(cik):010d}.json"
        if p.exists():
            continue
        if http is None:
            http = Http()
        body = http.get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json", "submissions")
        if body is None:
            print("no submissions", cik, file=sys.stderr)
            continue
        p.write_bytes(body)
        data = json.loads(body)
        for extra in data.get("filings", {}).get("files", []):
            q = SUBMISSIONS / extra["name"]
            if not q.exists():
                b2 = http.get(f"https://data.sec.gov/submissions/{extra['name']}", "submissions")
                if b2:
                    q.write_bytes(b2)
    print("submissions cached:", len(list(SUBMISSIONS.glob("CIK*.json"))), "http", dict(http.status) if http else {})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("count").set_defaults(fn=cmd_count)
    se = sub.add_parser("search")
    se.add_argument("--forms", default=FORMS)
    se.add_argument("--codes", nargs="*")
    se.add_argument("--extra", action="store_true", help="write raw/overseas/edgar/hits_extra.csv instead of hits.csv")
    se.set_defaults(fn=cmd_search)
    f = sub.add_parser("fetch")
    f.add_argument("--limit", type=int, default=0)
    f.add_argument("--rebuild", action="store_true")
    f.add_argument("--workers", type=int, default=6)
    f.set_defaults(fn=cmd_fetch)
    sub.add_parser("units").set_defaults(fn=cmd_units)
    b = sub.add_parser("batches")
    b.add_argument("--size", type=int, default=200)
    b.add_argument("--round", type=int, default=1)
    b.set_defaults(fn=cmd_batches)
    s = sub.add_parser("filings")
    s.add_argument("--ciks", nargs="*")
    s.add_argument("--from-file", default=str(UNITS))
    s.set_defaults(fn=cmd_filings)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
