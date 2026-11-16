"""Shared helpers for the annual_report relation scripts: paths, report index, page cache, name resolver.

Name resolution (README "節點解析"): exact match after normalisation against
  1. relations/annual_report/name_map.csv   (manual decisions made in this layer, raw -> node_id)
  2. ref/alias.csv                          (raw_name -> node_id, read-only)
  3. nodes.csv node_id / name / aliases     (read-only)
  4. ref/name_dict.csv name_short / name_full / name_en_short (TW listed, read-only)
A key that maps to more than one node_id is ambiguous and resolves to nothing.
No new node ids are issued here.
"""
import csv
import gzip
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]            # TZZ/圖譜資料
RAW = ROOT / "raw" / "annual_report_rel"
OUTDIR = ROOT / "relations" / "annual_report"
EXTRACTED_BY = "llm:claude-sonnet-5-5"


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


@lru_cache(maxsize=None)
def reports():
    """{(code, report_year:str): row of raw/annual_report_rel/reports.csv}"""
    return {(r["code"], r["report_year"]): r for r in read_csv(RAW / "reports.csv")}


@lru_cache(maxsize=64)
def pages(code, report_year):
    """page texts (index 0 = PDF page 1), NFKC-normalised: many PDFs use Kangxi-radical / compatibility
    code points ('⼈' U+2F08 for '人', '⽉', full-width digits) that would defeat keyword matching."""
    with gzip.open(RAW / "pages" / f"FY{report_year}" / f"{code}.json.gz", "rt", encoding="utf-8") as f:
        return [unicodedata.normalize("NFKC", t) for t in json.load(f)]


# ---------------------------------------------------------------- name normalisation
_ZH_SUFFIX = ["股份有限公司", "有限責任公司", "有限公司", "(股)公司", "(股)", "股份公司", "公司"]
_EN_SUFFIX = {"corporation", "corp", "incorporated", "inc", "company", "co", "limited", "ltd", "llc",
              "plc", "pte", "pty", "gmbh", "ag", "sa", "nv", "bv", "kk", "srl", "sdn", "bhd", "the"}


def norm(s):
    s = unicodedata.normalize("NFKC", s or "").lower().replace("臺", "台")
    # English legal-form words are stripped as whole trailing tokens, before spaces are removed
    toks = re.sub(r"[\.,，、'\"’`]", " ", s).split()
    while len(toks) > 1 and toks[-1] in _EN_SUFFIX:
        toks.pop()
    s = "".join(toks)
    changed = True
    while changed and s:
        changed = False
        for suf in _ZH_SUFFIX:
            if s.endswith(suf) and len(s) > len(suf) + 1:
                s = s[: -len(suf)]
                changed = True
    return s.strip("()-&")


@lru_cache(maxsize=None)
def _index():
    idx = {}

    def add(key, nid, src):
        k = norm(key)
        if len(k) < 2:
            return
        idx.setdefault(k, {})
        idx[k].setdefault(nid, src)

    nodes = read_csv(ROOT / "nodes.csv")
    node_ids = {r["node_id"] for r in nodes}
    for r in read_csv(ROOT / "ref" / "name_dict.csv"):
        for col in ("name_short", "name_full", "name_en_short"):
            if r[col]:
                add(r[col], r["code"], "name_dict")
    for r in nodes:
        add(r["name"], r["node_id"], "nodes")
        for a in (r["aliases"] or "").split(";"):
            if a.strip():
                add(a, r["node_id"], "nodes")
    for r in read_csv(ROOT / "ref" / "alias.csv"):
        if r.get("raw_name") and r.get("node_id"):
            add(r["raw_name"], r["node_id"], "alias")
    manual = {}
    mp = OUTDIR / "name_map.csv"
    if mp.exists():
        for r in read_csv(mp):
            manual[norm(r["raw_name"])] = r["node_id"]
    return idx, manual, node_ids


_PAREN_EN = re.compile(r"^(.*?)\s*[\(（]\s*([A-Za-z][A-Za-z0-9 .,&'\-]*)\s*[\)）]\s*$")
_NATION = re.compile(r"^(日本|美國|新加坡|韓國|德國)\s+(.+)$")      # a country word + space only; 「日商」「美商」 mark the legal origin


def _lookup(raw):
    idx, manual, _ = _index()
    k = norm(raw)
    if not k:
        return "", "none"
    if k in manual:
        return manual[k], ("manual" if manual[k] else "manual_none")
    hit = idx.get(k)
    if not hit:
        return "", "none"
    if len(hit) == 1:
        nid, src = next(iter(hit.items()))
        return nid, src
    return "", "ambiguous:" + "|".join(sorted(hit))


def resolve(raw):
    """-> (node_id or '', method). method in manual/alias/nodes/name_dict/ambiguous/none.
    When the printed name has no exact match, two lossless rewrites are tried (a unique exact hit is still required):
    a trailing Latin-letter parenthesis 「台積電 (TSMC)」 -> 「台積電」 or 「TSMC」, and a leading country word followed
    by a space 「美國 德州儀器」 removed. A parenthesis with a place name (「華通電腦(蘇州)有限公司」) is never stripped: that is a
    different legal entity."""
    nid, how = _lookup(raw)
    if nid or how.startswith(("ambiguous", "manual")):
        return nid, how
    m = _PAREN_EN.match(raw or "")
    variants = [m.group(1), m.group(2)] if m and len(m.group(1).strip()) >= 2 else []
    n = _NATION.match(m.group(1) if m else (raw or ""))
    if n:
        variants.append(n.group(2))
    for v in variants:
        nid, how = _lookup(v)
        if nid:
            return nid, how + "+rewrite"
    return "", "none"


def node_table():
    return {r["node_id"]: r for r in read_csv(ROOT / "nodes.csv")}


def listed_tw_codes():
    return {r["code"] for r in read_csv(ROOT / "ref" / "name_dict.csv")}


def t0_codes():
    return sorted(r["node_id"] for r in read_csv(ROOT / "nodes.csv") if r["graph_tier"] == "T0")
