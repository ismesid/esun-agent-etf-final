"""Map every node in nodes.csv to a price source and a revenue source -> ref/node_sources.csv.

Inputs (all read-only except raw/ref_src caches that --fetch writes):
  nodes.csv                                the graph's nodes (another process edits it; this script never writes it)
  ../../joyce's mvp/config/universe.csv    the 150 tradable tickers (price and revenue come from the data layer)
  ref/name_dict.csv                        TWSE/TPEx listed companies (market per code)
  ref/node_sources_manual.csv              human judgments; a row there REPLACES the automatic row of that node_id
  raw/ref_src/TPEx_mopsfin_t187ap03_R.json 興櫃公司基本資料 (code, abbreviation, full name)
  raw/ref_src/TWSE_t187ap03_P.json         公開發行公司基本資料
  raw/ref_src/mops_{rotc,pub}_t21sc03_<ROC year>_<month>_{0,1}.html
                                           MOPS monthly-revenue tables (Big5); a company only appears in the months it filed
  raw/ref_src/yahoo_check.csv              Yahoo chart API verification of every foreign-listed symbol
  raw/ref_src/sec_company_tickers.json, sec_check.csv   SEC ticker -> CIK, and which forms the company files

Usage (Python: `py -3.14 -I` or C:\\Users\\E2546\\AppData\\Local\\Python\\bin\\python.exe -I):
  map_node_sources.py            offline, deterministic: rebuild ref/node_sources.csv from the files above
  map_node_sources.py --fetch    first download whatever is missing (official lists, Yahoo checks, SEC), then rebuild.
                                 Already-cached files/symbols are not requested again; delete a file to refresh it.
  map_node_sources.py --check-yahoo SYMBOL [SYMBOL ...]   print the Yahoo meta of symbols (for judging manual rows)

Taiwan-government hosts (openapi.twse.com.tw, tpex.org.tw, mopsov.twse.com.tw) go through curl with certificate
verification ON (Python's ssl cannot validate their chains), 7.5 s apart. Yahoo: >= 2.2 s apart, HTTP 429 -> wait 60 s,
retry twice, then stop (cache so far is kept; no other source is tried). SEC: user agent is read from
raw/sec_user_agent.txt and never printed or written.

Rows whose category/price/revenue cannot be decided from the lists belong in ref/node_sources_manual.csv
(same columns plus `evidence`). Nothing in the output depends on time or on file ordering, so a rerun on unchanged
inputs is byte-identical.
"""
import argparse
import csv
import glob
import json
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # TZZ/圖譜資料
NODES = ROOT / "nodes.csv"
REF = ROOT / "ref"
SRC = ROOT / "raw" / "ref_src"
UNIVERSE = ROOT.parent.parent / "joyce's mvp" / "config" / "universe.csv"
NAME_DICT = REF / "name_dict.csv"
MANUAL = REF / "node_sources_manual.csv"
OUT = REF / "node_sources.csv"
YAHOO_CACHE = SRC / "yahoo_check.csv"
SEC_CACHE = SRC / "sec_check.csv"
SEC_TICKERS = SRC / "sec_company_tickers.json"
SEC_UA_FILE = ROOT / "raw" / "sec_user_agent.txt"

OUT_FIELDS = ["node_id", "name", "category", "price_source", "price_symbol", "revenue_source", "revenue_id",
              "proxy_parent", "proxy_basis", "confidence", "notes"]
MANUAL_FIELDS = OUT_FIELDS + ["evidence"]
CATEGORIES = {"T0_150", "tw_listed", "tw_emerging", "tw_public", "tw_private", "foreign_listed",
              "foreign_private", "anon"}
PRICE_SOURCES = {"data_layer", "twse", "tpex", "tpex_emerging", "yahoo", "none"}
REVENUE_SOURCES = {"data_layer", "finmind", "mops_rotc", "mops_pub", "sec_xbrl", "none"}
CONFIDENCE = ("low", "medium", "high")
YAHOO_CACHE_FIELDS = ["node_id", "symbol", "status", "exchange", "full_exchange", "long_name", "short_name",
                      "currency", "instrument_type", "first_trade", "last_bar", "tried", "note"]
SEC_CACHE_FIELDS = ["node_id", "cik", "sec_name", "tickers", "exchanges", "forms", "note"]

TRIAL_START = "2023-06-01"  # start of the trial backtest window; a Yahoo series that begins later has a gap

# Yahoo suffix candidates per exchange prefix of node_id (tried in order; the first that validates wins).
YAHOO_SUFFIXES = {
    "NASDAQ": [""], "NYSE": [""], "OTC": [""],
    "TSE": [".T"], "KRX": [".KS", ".KQ"], "SSE": [".SS"], "SZSE": [".SZ"], "HKEX": [".HK"], "TADAWUL": [".SR"],
    "EURONEXT": [".PA", ".AS", ".BR", ".LS"], "XETRA": [".DE"], "LSE": [".L"], "SIX": [".SW"],
}
US_EXCHANGES = {"NASDAQ", "NYSE", "OTC"}

OFFICIAL_FILES = [  # (url, file in raw/ref_src); fetched only when missing
    ("https://openapi.twse.com.tw/v1/opendata/t187ap03_L", "TWSE_t187ap03_L.json"),
    ("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O", "TPEx_mopsfin_t187ap03_O.json"),
    ("https://openapi.twse.com.tw/v1/opendata/t187ap03_P", "TWSE_t187ap03_P.json"),
    ("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_R", "TPEx_mopsfin_t187ap03_R.json"),
]
MOPS_MONTHS = ["115_7", "115_8", "115_9"]  # ROC year_month; union of months is more complete than one month
MOPS_KINDS = ["rotc", "pub"]
MOPS_PAGES = ["0", "1"]  # 0 = domestic companies, 1 = foreign-registered (KY)

LEGAL_SUFFIX = re.compile(r"(股份有限公司|\(股\)公司|\(股\))$")
MOPS_ROW = re.compile(r"<tr align=right><td align=center>([^<]*)</td><td align=left>([^<]*)</td>", re.I)
STOP_TOKENS = {"inc", "corp", "corporation", "co", "ltd", "limited", "holdings", "holding", "group", "plc", "ag",
               "nv", "sa", "the", "company", "kgaa", "se", "llc", "and", "of", "de"}


# ---------------------------------------------------------------- helpers
def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def norm(s):
    """Name key: NFKC, 臺->台, no spaces, casefold, trailing 股份有限公司 / (股)公司 / (股) removed."""
    s = unicodedata.normalize("NFKC", s or "").replace("臺", "台")
    s = re.sub(r"\s+", "", s).casefold()
    return LEGAL_SUFFIX.sub("", s)


def tokens(s):
    s = unicodedata.normalize("NFKC", s or "").casefold()
    s = re.sub(r"\(.*?\)", " ", s)  # a parenthesised part is the CJK name, not comparable with Yahoo's English
    return [t for t in re.findall(r"[a-z0-9]+", s) if t not in STOP_TOKENS]


def english_name_ok(node_name, *others):
    """True/False: do >=60% of the node's English tokens appear in one of the other names? None: cannot judge."""
    nt = tokens(node_name)
    if not nt:
        return None
    for o in others:
        ot = set(tokens(o))
        if ot and sum(t in ot for t in nt) / len(nt) >= 0.6:
            return True
    return False


def sec_cik10(cik):
    return str(int(cik)).zfill(10)


def worst(*confs):
    return min(confs, key=CONFIDENCE.index)


def join_notes(*parts):
    return "；".join(p for p in parts if p)


# ---------------------------------------------------------------- reference lists
def load_universe():
    return {r["ticker"].strip(): r for r in read_csv(UNIVERSE)}


def load_name_dict():
    return {r["code"]: r for r in read_csv(NAME_DICT)}


def parse_mops_tables():
    """{kind: {code: (abbr, set(month labels))}} from every raw/ref_src/mops_<kind>_t21sc03_<y>_<m>_<0|1>.html."""
    out = {k: {} for k in MOPS_KINDS}
    for path in sorted(glob.glob(str(SRC / "mops_*_t21sc03_*.html"))):
        m = re.match(r"mops_(rotc|pub)_t21sc03_(\d+_\d+)_[01]\.html$", Path(path).name)
        if not m:
            continue
        kind, month = m.groups()
        text = Path(path).read_bytes().decode("big5hkscs", errors="replace")
        for code, abbr in MOPS_ROW.findall(text):
            code, abbr = code.strip(), abbr.strip()
            if not code:
                continue
            prev = out[kind].get(code)
            months = (prev[1] if prev else set()) | {month}
            out[kind][code] = (abbr, months)
    return out


def load_master(path, code_k, short_k, full_k, en_k, date_k=None):
    p = SRC / path
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    return {d[code_k].strip(): dict(short=d[short_k].strip(), full=d[full_k].strip(), en=(d.get(en_k) or "").strip(),
                                    date=(d.get(date_k) or "").strip() if date_k else "")
            for d in data if d.get(code_k, "").strip()}


class Roster:
    """One official roster (興櫃 / 公開發行 / 上市櫃): code -> names, plus a name-key index."""

    def __init__(self, label, master, monthly=None):
        self.label = label
        self.names = {}  # code -> dict(short, full, en)
        self.months = {}  # code -> set of month labels in which the monthly-revenue table listed it
        for code, d in master.items():
            self.names[code] = dict(d)
        for code, (abbr, months) in (monthly or {}).items():
            self.names.setdefault(code, dict(short=abbr, full="", en="", date=""))
            self.months[code] = months
        self.index = {}  # key -> {code: "full"|"short"|"en"}
        for code, d in self.names.items():
            for kind in ("full", "short"):
                k = norm(d[kind])
                # a full name that equals the short name once 股份有限公司 is dropped is only a short-name match
                if k and not (kind == "full" and k == norm(d["short"])):
                    self.index.setdefault(k, {}).setdefault(code, kind)
            en = re.sub(r"\s+", "", d["en"]).casefold()
            if en and en.isascii():
                self.index.setdefault(en, {}).setdefault(code, "en")

    def lookup(self, keys):
        """{code: best match kind} over the node's name keys. full > short > en."""
        rank = {"full": 0, "short": 1, "en": 2}
        found = {}
        for k in keys:
            for code, kind in self.index.get(k, {}).items():
                if code not in found or rank[kind] < rank[found[code]]:
                    found[code] = kind
        return found

    def similar(self, keys, limit=3):
        """Looser, informational only: candidates whose full/short key starts with or contains a node key."""
        hits = []
        for code, d in sorted(self.names.items()):
            for kind in ("short", "full"):
                ck = norm(d[kind])
                if any(len(k) >= 2 and ck != k and (ck.startswith(k) or (len(k) >= 3 and k in ck)) for k in keys):
                    hits.append((code, d["short"] or d["full"]))
                    break
            if len(hits) >= limit:
                break
        return hits


def load_rosters():
    mops = parse_mops_tables()
    emg = Roster("興櫃", load_master("TPEx_mopsfin_t187ap03_R.json", "SecuritiesCompanyCode", "CompanyAbbreviation",
                                      "CompanyName", "Symbol", "DateOfListing"), mops["rotc"])
    pub = Roster("公開發行", load_master("TWSE_t187ap03_P.json", "公司代號", "公司簡稱", "公司名稱", "英文簡稱"),
                 mops["pub"])
    listed = Roster("上市櫃", {c: dict(short=r["name_short"], full=r["name_full"], en=r["name_en_short"])
                               for c, r in load_name_dict().items()})
    return emg, pub, listed


def node_keys(node):
    names = [node["name"]] + [a for a in (node.get("aliases") or "").split(";") if a.strip()]
    return sorted({k for k in (norm(n) for n in names) if k})


# ---------------------------------------------------------------- caches (Yahoo / SEC)
def load_cache(path, fields):
    if not path.exists():
        return {}
    return {r["node_id"]: r for r in read_csv(path)}


def save_cache(path, fields, cache):
    write_csv(path, fields, [{k: cache[n].get(k, "") for k in fields} for n in sorted(cache)])


def yahoo_candidates(node_id):
    ex, _, code = node_id.partition(":")
    sufs = YAHOO_SUFFIXES.get(ex)
    if not sufs:
        return []
    if ex == "HKEX":
        code = code.lstrip("0").zfill(4)
    return [code + s for s in sufs]


# ---------------------------------------------------------------- classification
def classify(node, universe, name_dict, emg, pub, listed, yahoo, sec):
    """Automatic judgment of one node -> (row dict, flags list). Flags feed the end-of-run attention list."""
    nid = node["node_id"]
    row = dict(node_id=nid, name=node["name"], category="", price_source="none", price_symbol="",
               revenue_source="none", revenue_id="", proxy_parent="", proxy_basis="", confidence="high", notes="")
    flags = []

    if nid.startswith("anon_"):
        row.update(category="anon", notes="代號節點，無數據來源")
        return row, flags

    if nid in universe:
        row.update(category="T0_150", price_source="data_layer", price_symbol=nid,
                   revenue_source="data_layer", revenue_id=nid)
        return row, flags

    if ":" in nid:
        return classify_foreign_listed(node, row, flags, yahoo, sec)

    if nid.isdigit():
        d = name_dict.get(nid)
        market = d["market"] if d else node.get("market", "")
        src = {"TWSE": "twse", "TPEx": "tpex"}.get(market)
        row.update(category="tw_listed", price_source=src or "none", price_symbol=nid if src else "",
                   revenue_source="finmind", revenue_id=nid)
        if not d:
            row["confidence"] = "medium"
            row["notes"] = f"不在 name_dict；市場別取自 nodes.csv({market})"
            flags.append("digit node not in name_dict")
        elif node.get("market") and node["market"] != market:
            row["notes"] = f"nodes.csv 市場別 {node['market']} 與 name_dict {market} 不同，取 name_dict"
            flags.append("market mismatch")
        return row, flags

    if node.get("country") == "TW":
        return classify_tw_unlisted(node, row, flags, emg, pub, listed)

    m = re.match(r"ext_sec_(\d+)$", nid)
    if m:
        row.update(category="foreign_private", revenue_source="sec_xbrl", revenue_id=sec_cik10(m.group(1)),
                   confidence="medium", notes="node_id 內含 SEC CIK；未驗證申報表單與是否掛牌")
        flags.append("ext_sec node needs manual check")
        return row, flags
    row.update(category="foreign_private", confidence="medium",
               notes="外國未上市／狀態不明，無公開數據來源"
               + ("；國別未知" if node.get("country") in ("", "unknown") else ""))
    return row, flags


def classify_foreign_listed(node, row, flags, yahoo, sec):
    nid = node["node_id"]
    ex = nid.partition(":")[0]
    row["category"] = "foreign_listed"
    notes = []
    conf = "high"
    y = yahoo.get(nid)
    cands = yahoo_candidates(nid)
    if y is None:
        if cands:
            row.update(price_source="yahoo", price_symbol=cands[0])
        conf = "low"
        notes.append("Yahoo 尚未驗證(跑 --fetch)" if cands else f"交易所 {ex} 沒有 Yahoo 後綴規則，需人工補")
        flags.append("yahoo unverified")
    elif y["status"] in ("ok", "delisted"):
        row.update(price_source="yahoo", price_symbol=y["symbol"])
        ok = english_name_ok(node["name"], y["long_name"], y["short_name"])
        if y["status"] == "delisted":
            conf = "medium"
            notes.append(f"近 5 日無報價：Yahoo 資料 {y['first_trade']}～{y['last_bar']}（下市或併購）")
        if y["first_trade"] and y["first_trade"] > TRIAL_START:
            notes.append(f"Yahoo 最早資料 {y['first_trade']}，晚於試跑窗起點 {TRIAL_START}")
        if ok is False:
            conf = worst(conf, "medium")
            notes.append(f"Yahoo 名稱「{y['long_name'] or y['short_name']}」與節點名不一致，需人工確認")
            flags.append("yahoo name mismatch")
        elif ok is None:
            conf = worst(conf, "medium")
            notes.append(f"節點名無英文可比對；Yahoo 名稱「{y['long_name'] or y['short_name']}」")
            flags.append("yahoo name not comparable")
        if y["note"]:
            notes.append(y["note"])
    else:
        conf = "low"
        notes.append(f"Yahoo 驗證失敗({y['tried']})：{y['note']}")
        flags.append("yahoo failed")

    s = sec.get(nid)
    if ex in US_EXCHANGES and s:
        ok = english_name_ok(node["name"], s["sec_name"])
        row.update(revenue_source="sec_xbrl", revenue_id=sec_cik10(s["cik"]))
        notes.append(f"SEC 申報：{s['forms']}")
        if ok is False:
            conf = worst(conf, "medium")
            notes.append(f"SEC 名稱「{s['sec_name']}」與節點名不一致，需人工確認")
            flags.append("sec name mismatch")
        if s["note"]:
            notes.append(s["note"])
    elif ex in US_EXCHANGES and sec:
        notes.append("SEC 清單查無此代號，營收無來源")
        flags.append("US ticker without CIK")
    row["confidence"] = conf
    row["notes"] = join_notes(*notes)
    return row, flags


def classify_tw_unlisted(node, row, flags, emg, pub, listed):
    keys = node_keys(node)
    hit_e, hit_p, hit_l = emg.lookup(keys), pub.lookup(keys), listed.lookup(keys)
    codes = sorted(set(hit_e) | set(hit_p))
    if len(codes) == 1 and not hit_l:
        code = codes[0]
        roster, cat, rsrc, psrc = (emg, "tw_emerging", "mops_rotc", "tpex_emerging") if code in hit_e else \
                                  (pub, "tw_public", "mops_pub", "none")
        kind = (hit_e or hit_p)[code]
        d = roster.names[code]
        months = sorted(roster.months.get(code, ()))
        row.update(category=cat, price_source=psrc, price_symbol=code if psrc != "none" else "",
                   revenue_source=rsrc, revenue_id=code,
                   confidence="high" if kind == "full" else "medium")
        how = {"full": "全名精確相同", "short": "僅簡稱精確相同", "en": "僅英文簡稱相同"}[kind]
        if kind == "en":
            row["confidence"] = "low"
        row["notes"] = join_notes(
            f"{roster.label}清單 {code} {d['short']}" + (f"（{d['full']}）" if d["full"] else "") + f"，{how}",
            f"月營收表出現於 {','.join(months)}" if months else "三個月營收表皆未列出，MOPS 可能無該月營收",
            f"興櫃日 {d['date'][:4]}-{d['date'][4:6]}-{d['date'][6:8]}（之前無興櫃報價）"
            if cat == "tw_emerging" and len(d.get("date", "")) == 8 else "",
            "公開發行公司無公開報價" if cat == "tw_public" else "")
        return row, flags
    row.update(category="tw_private", confidence="medium")
    notes = []
    if len(codes) > 1 or hit_l:
        row["confidence"] = "low"
        everyone = [f"興櫃 {c}" for c in sorted(hit_e)] + [f"公發 {c}" for c in sorted(hit_p)] + \
                   [f"上市櫃 {c}" for c in sorted(hit_l)]
        notes.append("名稱命中多個或含上市櫃，無法確認同一法人：" + "、".join(everyone))
        flags.append("ambiguous roster match")
    else:
        sim = [f"{lab} {c} {n}" for lab, r in (("興櫃", emg), ("公發", pub), ("上市櫃", listed))
               for c, n in r.similar(keys)]
        if sim:
            row["confidence"] = "low"
            notes.append("名稱相似但未確認同一法人：" + "、".join(sim[:4]))
    row["notes"] = join_notes("未命中興櫃／公開發行清單，視為未上市未公發", *notes)
    return row, flags


# ---------------------------------------------------------------- manual merge
def load_manual(nodes_by_id):
    if not MANUAL.exists():
        return {}, []
    rows, problems = {}, []
    for i, r in enumerate(read_csv(MANUAL), start=2):
        nid = (r.get("node_id") or "").strip()
        where = f"{MANUAL.name}:{i} {nid}"
        if not nid:
            problems.append(f"{where}: node_id empty")
            continue
        if nid in rows:
            problems.append(f"{where}: duplicate node_id")
            continue
        if nid not in nodes_by_id:
            problems.append(f"{where}: node_id not in nodes.csv (ignored)")
            continue
        r = {k: (r.get(k) or "").strip() for k in MANUAL_FIELDS}
        if r["category"] not in CATEGORIES:
            problems.append(f"{where}: bad category {r['category']!r}")
        if r["price_source"] not in PRICE_SOURCES:
            problems.append(f"{where}: bad price_source {r['price_source']!r}")
        if r["revenue_source"] not in REVENUE_SOURCES:
            problems.append(f"{where}: bad revenue_source {r['revenue_source']!r}")
        if r["confidence"] not in CONFIDENCE:
            problems.append(f"{where}: bad confidence {r['confidence']!r}")
        if r["proxy_parent"] and r["proxy_parent"] not in nodes_by_id:
            problems.append(f"{where}: proxy_parent {r['proxy_parent']!r} not in nodes.csv")
        if r["proxy_parent"] and not (r["proxy_basis"] and r["evidence"]):
            problems.append(f"{where}: proxy_parent needs proxy_basis and evidence")
        rows[nid] = r
    return rows, problems


def validate_rows(rows):
    """Consistency of the final rows (catches slips in the manual file). Returns a list of problem strings."""
    bad = []
    for r in rows:
        nid, where = r["node_id"], r["node_id"]
        if r["price_source"] == "none" and r["price_symbol"]:
            bad.append(f"{where}: price_source none but price_symbol {r['price_symbol']!r}")
        if r["price_source"] != "none" and not r["price_symbol"]:
            bad.append(f"{where}: price_source {r['price_source']} without price_symbol")
        if r["revenue_source"] == "none" and r["revenue_id"]:
            bad.append(f"{where}: revenue_source none but revenue_id {r['revenue_id']!r}")
        if r["revenue_source"] != "none" and not r["revenue_id"]:
            bad.append(f"{where}: revenue_source {r['revenue_source']} without revenue_id")
        if r["revenue_source"] == "sec_xbrl" and not re.fullmatch(r"\d{10}", r["revenue_id"]):
            bad.append(f"{where}: sec_xbrl revenue_id must be a 10-digit CIK, got {r['revenue_id']!r}")
        if r["proxy_parent"] and (r["proxy_parent"] == nid or not r["proxy_basis"]):
            bad.append(f"{where}: proxy_parent {r['proxy_parent']!r} is self or has no proxy_basis")
        if (r["category"] == "anon") != nid.startswith("anon_"):
            bad.append(f"{where}: category {r['category']} does not match node_id prefix")
        if r["category"] == "T0_150" and (r["price_source"], r["revenue_source"]) != ("data_layer", "data_layer"):
            bad.append(f"{where}: T0_150 must use data_layer for price and revenue")
        if r["category"] != "T0_150" and "data_layer" in (r["price_source"], r["revenue_source"]):
            bad.append(f"{where}: data_layer is only for T0_150 nodes")
    return bad


# ---------------------------------------------------------------- fetching
class Throttle:
    def __init__(self):
        self.last = {}

    def wait(self, host, gap):
        dt = time.monotonic() - self.last.get(host, -1e9)
        if dt < gap:
            time.sleep(gap - dt)
        self.last[host] = time.monotonic()


THROTTLE = Throttle()
GOV_GAP, YAHOO_GAP, SEC_GAP = 7.5, 2.2, 0.25


def curl(url, host, gap, user_agent="Mozilla/5.0", accept=None):
    """GET via curl (certificate verification stays on). Returns (http_code, body). The command line is never shown."""
    THROTTLE.wait(host, gap)
    cmd = ["curl", "-sS", "-m", "120", "-A", user_agent]
    if accept:
        cmd += ["-H", f"Accept: {accept}"]
    cmd += ["-w", "\n%{http_code}", url]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"curl rc={r.returncode} for {url}")
    body, _, code = r.stdout.rpartition(b"\n")
    return int(code), body


def fetch_official():
    SRC.mkdir(parents=True, exist_ok=True)
    todo = [(u, SRC / f) for u, f in OFFICIAL_FILES]
    for kind in MOPS_KINDS:
        for ym in MOPS_MONTHS:
            for pg in MOPS_PAGES:
                todo.append((f"https://mopsov.twse.com.tw/nas/t21/{kind}/t21sc03_{ym}_{pg}.html",
                             SRC / f"mops_{kind}_t21sc03_{ym}_{pg}.html"))
    for url, path in todo:
        if path.exists():
            continue
        code, body = curl(url, "gov", GOV_GAP, accept="application/json" if "openapi" in url else None)
        if code != 200 or not body:
            raise SystemExit(f"STOP: HTTP {code} for {url}")
        path.write_bytes(body)
        print(f"fetched {path.name} ({len(body)} bytes)", file=sys.stderr)


class RateLimited(Exception):
    pass


def yahoo_chart(symbol, query="range=5d&interval=1d"):
    """Return the parsed Yahoo chart result dict, or None for 'Not Found' / 'Data doesn't exist'."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol)}?{query}"
    for attempt in range(3):
        code, body = curl(url, "yahoo", YAHOO_GAP)
        if code == 429:
            if attempt == 2:
                raise RateLimited(symbol)
            print(f"429 on {symbol}; waiting 60 s", file=sys.stderr)
            time.sleep(60)
            continue
        break
    if code not in (200, 400, 404):
        raise RuntimeError(f"Yahoo HTTP {code} for {symbol}")
    chart = json.loads(body.decode("utf-8"))["chart"]
    if chart.get("error"):
        return None
    return chart["result"][0]


def ymd(ts):
    # firstTradeDate can be negative (pre-1970); fromtimestamp() fails on Windows for those
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=ts)).strftime("%Y-%m-%d") if ts else ""


def yahoo_record(node, symbol, res, status, tried, note=""):
    meta = res["meta"] if res else {}
    ts = (res or {}).get("timestamp") or []
    return dict(node_id=node["node_id"], symbol=symbol, status=status, exchange=meta.get("exchangeName", ""),
                full_exchange=meta.get("fullExchangeName", ""), long_name=meta.get("longName", ""),
                short_name=meta.get("shortName", ""), currency=meta.get("currency", ""),
                instrument_type=meta.get("instrumentType", ""), first_trade=ymd(meta.get("firstTradeDate")),
                last_bar=ymd(ts[-1]) if ts else "", tried=";".join(tried), note=note)


def verify_yahoo_node(node):
    cands = yahoo_candidates(node["node_id"])
    tried, first_hit, stale = [], None, []
    for sym in cands:
        tried.append(sym)
        res = yahoo_chart(sym)
        if res is None:
            continue
        if not res.get("timestamp"):  # the symbol exists but has no bar in the last 5 days
            stale.append(sym)
            continue
        rec = yahoo_record(node, sym, res, "ok", tried)
        if english_name_ok(node["name"], rec["long_name"], rec["short_name"]) is not False:
            return rec
        first_hit = first_hit or rec
    if first_hit:
        first_hit["note"] = f"候選 {';'.join(tried)}，名稱皆不符，取第一個有報價者"
        return first_hit
    # no recent bars on any candidate: look for history (delisted or merged company)
    for sym in stale or cands:
        res = yahoo_chart(sym, "range=max&interval=1mo")
        if res and res.get("timestamp"):
            last = res["timestamp"][-1]
            daily = yahoo_chart(sym, f"period1={last}&period2={last + 40 * 86400}&interval=1d")
            rec = yahoo_record(node, sym, daily or res, "delisted", tried)
            rec["first_trade"] = ymd(res["meta"].get("firstTradeDate") or res["timestamp"][0])
            if not rec["last_bar"]:
                rec["last_bar"] = ymd(last)
            return rec
    return dict(node_id=node["node_id"], symbol="", status="fail", exchange="", full_exchange="", long_name="",
                short_name="", currency="", instrument_type="", first_trade="", last_bar="", tried=";".join(tried),
                note="Yahoo 回「No data found」，近期與歷史皆無資料" if cands else "無候選代號")


def fetch_yahoo(nodes, universe):
    cache = load_cache(YAHOO_CACHE, YAHOO_CACHE_FIELDS)
    todo = [n for n in nodes if ":" in n["node_id"] and n["node_id"] not in universe and n["node_id"] not in cache]
    for i, n in enumerate(todo, 1):
        try:
            cache[n["node_id"]] = verify_yahoo_node(n)
        except RateLimited as e:
            save_cache(YAHOO_CACHE, YAHOO_CACHE_FIELDS, cache)
            raise SystemExit(f"STOP: Yahoo kept returning 429 at {e}; {len(todo) - i + 1} nodes left unverified.")
        save_cache(YAHOO_CACHE, YAHOO_CACHE_FIELDS, cache)
        r = cache[n["node_id"]]
        print(f"[{i}/{len(todo)}] {n['node_id']} -> {r['symbol'] or '-'} {r['status']} {r['long_name']}", file=sys.stderr)


def sec_user_agent():
    return SEC_UA_FILE.read_text(encoding="utf-8").strip()


def sec_get(url):
    code, body = curl(url, "sec", SEC_GAP, user_agent=sec_user_agent())
    if code != 200:
        raise SystemExit(f"STOP: SEC HTTP {code} for {url} (user agent not shown)")
    return body


def fetch_sec(nodes, universe):
    if not SEC_TICKERS.exists():
        SEC_TICKERS.write_bytes(sec_get("https://www.sec.gov/files/company_tickers.json"))
    tickers = {}
    for d in json.loads(SEC_TICKERS.read_text(encoding="utf-8")).values():
        tickers.setdefault(d["ticker"].upper(), d)
    cache = load_cache(SEC_CACHE, SEC_CACHE_FIELDS)
    for n in nodes:
        nid = n["node_id"]
        ex, _, code = nid.partition(":")
        if ex not in US_EXCHANGES or nid in universe or nid in cache:
            continue
        d = tickers.get(code.upper())
        if not d:
            continue
        sub = json.loads(sec_get(f"https://data.sec.gov/submissions/CIK{sec_cik10(d['cik_str'])}.json"))
        forms = Counter(sub["filings"]["recent"]["form"])
        kinds = [f for f in ("10-K", "10-Q", "20-F", "40-F", "6-K") if forms.get(f)]
        cache[nid] = dict(node_id=nid, cik=sec_cik10(d["cik_str"]), sec_name=sub.get("name", d["title"]),
                          tickers=";".join(sub.get("tickers", [])), exchanges=";".join(sub.get("exchanges", [])),
                          forms="/".join(kinds) or "none", note="")
        save_cache(SEC_CACHE, SEC_CACHE_FIELDS, cache)
        print(f"sec {nid} -> {cache[nid]['cik']} {cache[nid]['sec_name']} {cache[nid]['forms']}", file=sys.stderr)


def check_yahoo(symbols):
    for s in symbols:
        res = yahoo_chart(s)
        if res is None or not res.get("timestamp"):
            hist = yahoo_chart(s, "range=max&interval=1mo")
            if hist and hist.get("timestamp"):
                m = hist["meta"]
                print(f"{s}	NO RECENT BARS, HISTORY {ymd(hist['timestamp'][0])}..{ymd(hist['timestamp'][-1])}	"
                      f"{m.get('exchangeName')}	{m.get('longName') or m.get('shortName')}")
            else:
                print(f"{s}	NOT FOUND")
            continue
        m = res["meta"]
        ts = res["timestamp"]
        print(f"{s}	OK	{m.get('exchangeName')}/{m.get('fullExchangeName')}	{m.get('instrumentType')}	"
              f"{m.get('currency')}	{m.get('longName') or m.get('shortName')}	first trade "
              f"{ymd(m.get('firstTradeDate'))} last bar {ymd(ts[-1])}")


# ---------------------------------------------------------------- main
def build(nodes, universe):
    name_dict = load_name_dict()
    emg, pub, listed = load_rosters()
    yahoo = load_cache(YAHOO_CACHE, YAHOO_CACHE_FIELDS)
    sec = load_cache(SEC_CACHE, SEC_CACHE_FIELDS)
    nodes_by_id = {n["node_id"]: n for n in nodes}
    manual, problems = load_manual(nodes_by_id)

    rows, attention, overrides = [], [], []
    for n in nodes:
        row, flags = classify(n, universe, name_dict, emg, pub, listed, yahoo, sec)
        m = manual.get(n["node_id"])
        if m:
            if m["category"] != row["category"]:
                overrides.append(f"{n['node_id']}: auto {row['category']} -> manual {m['category']}")
            row = {k: m[k] for k in OUT_FIELDS}
            row["name"] = n["name"]
            flags = []
        rows.append(row)
        for f in flags:
            attention.append((f, n["node_id"]))
    problems += validate_rows(rows)
    write_csv(OUT, OUT_FIELDS, rows)
    return rows, attention, overrides, problems, manual


def summarize(rows, attention, overrides, problems, manual, universe, nodes):
    ids = {n["node_id"] for n in nodes}
    print(f"wrote {len(rows)} rows -> {OUT}")
    for label, key in (("category", "category"), ("price_source", "price_source"),
                       ("revenue_source", "revenue_source"), ("confidence", "confidence")):
        print(f"{label}: " + ", ".join(f"{k}={v}" for k, v in sorted(Counter(r[key] for r in rows).items())))
    print(f"proxy_parent filled: {sum(1 for r in rows if r['proxy_parent'])}; manual rows used: {len(manual)}")
    missing = sorted(set(universe) - ids)
    if missing:
        print(f"universe tickers not (yet) in nodes.csv: {len(missing)}")
    if overrides:
        print("manual changes the automatic category of:")
        for o in overrides:
            print("  " + o)
    if attention:
        print("needs attention (automatic judgment uncertain; fix via --fetch or the manual file):")
        by = {}
        for f, nid in attention:
            by.setdefault(f, []).append(nid)
        for f in sorted(by):
            print(f"  {f}: {len(by[f])}: " + ", ".join(by[f][:25]) + (" ..." if len(by[f]) > 25 else ""))
    if problems:
        print("manual file problems:")
        for p in problems:
            print("  " + p)
        return 1
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fetch", action="store_true", help="download missing lists / Yahoo checks / SEC data first")
    ap.add_argument("--check-yahoo", nargs="+", metavar="SYMBOL", help="print Yahoo meta of the symbols and exit")
    a = ap.parse_args()
    if a.check_yahoo:
        check_yahoo(a.check_yahoo)
        return 0
    nodes = read_csv(NODES)
    universe = load_universe()
    if a.fetch:
        fetch_official()
        fetch_yahoo(nodes, universe)
        fetch_sec(nodes, universe)
    rows, attention, overrides, problems, manual = build(nodes, universe)
    return summarize(rows, attention, overrides, problems, manual, universe, nodes)


if __name__ == "__main__":
    sys.exit(main())
