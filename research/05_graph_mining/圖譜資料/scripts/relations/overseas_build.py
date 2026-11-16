"""relations/overseas: assemble edges.csv from (1) classified SEC EDGAR sentences and (2) public supplier lists,
then write the coverage report.

Run from TZZ/圖譜資料:  python -I -X utf8 scripts/relations/overseas_build.py [edges|coverage|sample|all]

Inputs (all produced by overseas_edgar.py / overseas_lists.py / the classifier agents):
  raw/overseas/edgar/units.jsonl, raw/overseas/edgar/classified/*.csv, raw/overseas/edgar/hits.csv,
  raw/overseas/edgar/submissions/CIK*.json, raw/overseas/edgar/company_tickers_exchange.json
  relations/overseas/list_editions.csv, raw/overseas/lists/<owner>/llm_<edition>.csv, <edition>.meta.json
Outputs:
  relations/overseas/edges.csv            (spec: relations/README.md; rel_id OVS_nnnnnn, stable across re-runs)
  raw/overseas/edgar/classified_all.csv   (every unit with its final label, edge or not)
  relations/overseas/coverage_by_year.csv, relations/overseas/coverage_t0.csv
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REL = ROOT / "relations" / "overseas"
RAW = ROOT / "raw" / "overseas"
EDG = RAW / "edgar"
EDGES = REL / "edges.csv"
FIELDS = ["rel_id", "src", "dst", "src_raw", "dst_raw", "relation", "directed", "weight", "weight_type", "confidence",
          "period", "valid_from", "valid_to", "source_type", "source_ref", "source_page", "snippet", "extracted_by",
          "verified", "notes"]
LLM = "llm:claude-sonnet-5-5"
TODAY = date(2026, 10, 16)
ANNUAL_FORMS = {"10-K", "10-K405", "10-KT", "20-F", "40-F", "10-KSB"}
MERGER_3711 = "2018-04-30"   # ASE Technology Holding formed; SPIL became its subsidiary


def read_csv(p):
    return list(csv.DictReader(open(p, encoding="utf-8", newline="")))


def load_ref():
    nodes = {r["node_id"]: r for r in read_csv(ROOT / "nodes.csv")}
    nd = {r["code"]: r for r in read_csv(ROOT / "ref" / "name_dict.csv")}
    src = {r["node_id"]: r for r in read_csv(ROOT / "ref" / "node_sources.csv")}
    return nodes, nd, src


# ------------------------------------------------------------------ Taiwan side: printed name -> code
DISAMBIG = [  # (regex on printed name, code or '', note) -- checked before the unit's search code
    (r"Wistron\s+NeWeb", "6285", "Wistron NeWeb (6285), not Wistron 3231"),
    (r"Wistron\s+(Information Technology|ITS)", "4953", "Wistron ITS (4953), not Wistron 3231"),
    (r"Foxconn\s+Technology\s+(Co\b|Company)", "2354", "Foxconn Technology Co. (2354), Hon Hai affiliate listed separately"),
    (r"Foxconn\s+Interconnect", "2317", "Foxconn Interconnect Technology (HK:6088), Hon Hai subsidiary -> parent"),
    (r"Taiwan\s+Semiconductor\s+Co(\b|\.|mpany)(?!.*Manufactur)", "5425", "Taiwan Semiconductor Co. (5425), not TSMC"),
    (r"Lite-?On\s+Semiconductor", "", "Lite-On Semiconductor (5305, merged into Diodes 2020); not 2301"),
    (r"\bSYNNEX\s+Corp", "", "US SYNNEX Corp (TD SYNNEX); not Taiwan 2347"),
]


def resolve_tw(code, printed, file_date):
    """-> (code or '', note).  printed = TW name as printed in the source."""
    for rx, c, note in DISAMBIG:
        if re.search(rx, printed or "", re.I):
            return c, note
    p = printed or ""
    if re.search(r"Inventec\s+Appliances", p, re.I):
        if file_date < "2019-01-01":
            return "2356", "Inventec Appliances = Inventec subsidiary (listed as 3367 until 2012; sold to Luxshare in 2018)"
        return "", "Inventec Appliances was sold to Luxshare in 2018; not mapped to 2356"
    if code == "3711":
        if re.search(r"Siliconware|SPIL", p, re.I) and file_date < MERGER_3711:
            return "", "SPIL (2325) was a separate listed company until 2018-04-30 (merged into 3711)"
        if re.search(r"Siliconware|SPIL", p, re.I):
            return "3711", "SPIL is a 100% subsidiary of 3711 since 2018-04-30"
        if re.search(r"Advanced Semiconductor Engineering|ASE Inc|ASE Test", p, re.I) and file_date < MERGER_3711:
            return "3711", "ASE Inc. listed as 2311 until 2018-04-30; 3711 is its successor holding company"
    return code, ""


# ------------------------------------------------------------------ foreign side: SEC filer -> node
def filer_resolver(nodes):
    tick = {}
    p = EDG / "company_tickers_exchange.json"
    if p.exists():
        tj = json.loads(p.read_text(encoding="utf-8"))
        idx = {c: i for i, c in enumerate(tj["fields"])}
        for row in tj["data"]:
            cik = str(row[idx["cik"]])
            if cik not in tick and row[idx["ticker"]]:
                tick[cik] = (row[idx["ticker"]], row[idx["exchange"]] or "")
    exch = {"Nasdaq": "NASDAQ", "NYSE": "NYSE", "CBOE": "CBOE", "OTC": "OTC"}
    override = {}
    po = ROOT / "raw" / "edgar" / "pilot_filer_override.csv"   # read-only: CIK -> existing Taiwan node
    if po.exists():
        override = {r["cik"]: r["node_id"] for r in read_csv(po)}

    def res(cik, display_tickers):
        if cik in override:
            return override[cik], f"node via existing filer override"
        t = tick.get(cik)
        if t:
            nid = f"{exch.get(t[1], t[1])}:{t[0]}"
            if nid in nodes:
                return nid, f"ticker={nid}"
            return "", f"ticker={nid} (current SEC ticker; not in nodes.csv)"
        if display_tickers:
            return "", f"ticker_at_filing={display_tickers} (no current SEC ticker)"
        return "", "no ticker"
    return res


# ------------------------------------------------------------------ annual-report dates (valid_to)
def annual_dates(cik):
    p = EDG / "submissions" / f"CIK{int(cik):010d}.json"
    if not p.exists():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    out = set()
    blocks = [data.get("filings", {}).get("recent", {})]
    for extra in data.get("filings", {}).get("files", []):
        q = EDG / "submissions" / extra["name"]
        if q.exists():
            blocks.append(json.loads(q.read_text(encoding="utf-8")))
    for b in blocks:
        for form, d in zip(b.get("form", []), b.get("filingDate", [])):
            if form in ANNUAL_FORMS:
                out.add(d)
    return sorted(out)


def next_after(dates, d):
    for x in dates or []:
        if x > d:
            return x
    return ""


def fiscal_period(period_ending, file_date):
    if period_ending:
        y, m, dd = (int(x) for x in period_ending.split("-"))
        return f"FY{y - 1 if (m == 1 and dd <= 7) else y}"
    y, m = int(file_date[:4]), int(file_date[5:7])
    return f"FY{y - 1 if m <= 6 else y}"


def doc_url(cik, accession, filename):
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{filename}"


def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


# ------------------------------------------------------------------ EDGAR rows
def edgar_rows(nodes, nd):
    units = {json.loads(l)["unit_id"]: json.loads(l) for l in open(EDG / "units.jsonl", encoding="utf-8")}
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from overseas_edgar import classified_units
    cls = {k: v for k, v in classified_units().items() if k in units}
    from overseas_edgar import all_hits
    meta = {}
    for h in all_hits():
        meta[(h["accession"], h["filename"])] = h
    res = filer_resolver(nodes)
    # classified_all (raw, every unit)
    with open(EDG / "classified_all.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["unit_id", "filer_cik", "filer_name", "tw_code", "printed", "n_filings", "first_date", "last_date",
                    "rule_label", "label", "tw_role", "evidence", "share_pct", "share_basis", "key_sentence", "note"])
        for uid, u in units.items():
            c = cls.get(uid, {})
            dates = sorted(o["file_date"] for o in u["occ"])
            w.writerow([uid, u["filer_cik"], u["filer_name"], u["code"], u["printed"], len(u["occ"]), dates[0],
                        dates[-1], u["rule_label"], c.get("label", "" if u["rule_label"] else "not_classified"),
                        c.get("tw_role", ""), c.get("evidence", ""), c.get("share_pct", ""), c.get("share_basis", ""),
                        norm_ws(c.get("key_sentence", ""))[:400], c.get("note", "")])
    # every filing's own sentence for each unit (units keep only the latest wording)
    from overseas_edgar import norm_key, MENTIONS
    pos_units = {(units[k]["filer_cik"], units[k]["code"], norm_key(units[k]["sentence"]))
                 for k, c in cls.items() if c["label"] in ("supplier", "foundry", "customer")}
    occ_sentence = {}
    for line in open(MENTIONS, encoding="utf-8"):
        mm = json.loads(line)
        nk = norm_key(mm["sentence"])
        if (mm["filer_cik"], mm["code"], nk) in pos_units:
            occ_sentence.setdefault((mm["doc_key"], mm["code"], nk), mm["sentence"])
    # positive classifications -> one candidate per (filer, code, direction, filing accession)
    cand = {}
    problems = []
    dropped = Counter()
    for uid, c in cls.items():
        if c["label"] not in ("supplier", "foundry", "customer"):
            continue
        # precision-check findings: relations the classifier itself flagged as indirect (sub-tier, "via" an ASIC
        # vendor / contract manufacturer) or as a sales-agency channel are not direct supply edges
        if re.search(r"\bindirect|sub-?tier|second-?tier|subcontractor of|\bvia\b|sales agent|agency", c.get("note", ""), re.I):
            dropped["indirect_or_agency"] += 1
            continue
        u = units[uid]
        direction = "tw_supplier" if c["label"] in ("supplier", "foundry") else "tw_customer"
        key_sent = norm_ws(c.get("key_sentence", ""))
        if not key_sent or norm_ws(key_sent)[:60].lower() not in norm_ws(u["context"] + " " + u["sentence"]).lower():
            # key sentence must be verbatim from the unit text; otherwise fall back to the unit sentence
            problems.append(f"{uid}: key_sentence not verbatim -> using unit sentence")
            key_sent = norm_ws(u["sentence"])
        ev = c.get("evidence", "B").strip().upper()
        if ev not in ("A", "B", "C"):
            ev = "B"
        share = (c.get("share_pct") or "").strip().rstrip("%")
        try:
            share = f"{float(share):g}" if share else ""
        except ValueError:
            share = ""
        floor_note = ""
        if share and re.search(r"lower bound|more than \d|\d+% or more|>\s*\d|at least \d|floor", c.get("note", ""), re.I):
            share, floor_note = "", "share is only a threshold (e.g. 'more than 10%'); weight left blank"
        if ev == "A" and not share:
            ev = "B"
        nk = norm_key(u["sentence"])
        for o in u["occ"]:
            m = meta.get((o["accession"], o["doc_key"].split("__", 1)[1]), {})
            k = (u["filer_cik"], u["code"], direction, o["accession"])
            # a unit merges filings whose sentence differs only in numbers: check share and snippet against
            # THIS filing's own sentence
            occ_sent = norm_ws(occ_sentence.get((o["doc_key"], u["code"], nk), u["sentence"]))
            ev_o, share_o, note_o = ev, share, floor_note
            if share and not re.search(r"(?<![\d.])" + re.escape(share) + r"(\.0+)?\s*(%|percent)", occ_sent):
                ev_o, share_o = ("B" if ev == "A" else ev), ""
                note_o = "share stated in another year's wording, not in this filing's sentence; weight dropped"
            elif share and len(set(re.findall(r"\b20\d{2}\b", occ_sent))) >= 2 and \
                    len(re.findall(r"\d+(?:\.\d+)?\s*(?:%|percent)", occ_sent)) >= 2:
                ev_o, share_o = ("B" if ev == "A" else ev), ""
                note_o = "sentence gives shares for several years; share not attributed to this period, weight dropped"
            key_o = key_sent if key_sent.lower()[:60] in occ_sent.lower() else occ_sent
            rank = ({"A": 3, "B": 2, "C": 1}[ev_o], bool(share_o))
            if k not in cand or rank > cand[k]["rank"]:
                cand[k] = {"rank": rank, "u": u, "c": c, "occ": o, "meta": m, "ev": ev_o, "share": share_o,
                           "key": key_o, "uid": uid, "note_o": note_o}
    # one row per (filer, code, direction, fiscal period); originals beat amendments (earliest filing date)
    best = {}
    for (cik, code, direction, acc), x in cand.items():
        m = x["meta"]
        fd = x["occ"]["file_date"]
        period = fiscal_period(m.get("period_ending", ""), fd)
        k = (cik, code, direction, period)
        if k not in best or (fd, -x["rank"][0]) < (best[k]["occ"]["file_date"], -best[k]["rank"][0]):
            best[k] = x
            x["period"] = period
    rows = []
    adates = {}
    for (cik, code, direction, period), x in sorted(best.items()):
        u, c, o, m = x["u"], x["c"], x["occ"], x["meta"]
        fd = o["file_date"]
        printed = (c.get("printed_name") or u["printed"]).strip()
        tw, tw_note = resolve_tw(code, printed, fd)
        forced = re.search(r"entity=(\d{4})", c.get("note", ""))   # classifier identified a different TW entity
        if forced:
            tw, tw_note = forced.group(1), f"classifier: entity is {forced.group(1)} (printed '{printed}')"
        if tw and tw not in nd and tw not in nodes:
            tw_note += f"; code {tw} not in name_dict/nodes"
            tw = ""
        filer_node, filer_note = res(cik, m.get("display_tickers", ""))
        if cik not in adates:
            adates[cik] = annual_dates(cik)
        vt = next_after(adates[cik], fd)
        vt_note = ""
        if not vt:
            fdd = date.fromisoformat(fd)
            if adates[cik] is not None and (TODAY - fdd).days > 456:
                vt = (fdd + timedelta(days=456)).isoformat()
                vt_note = "valid_to=filing+15 months (filer filed no later annual report)"
            elif adates[cik] is None:
                vt = (fdd + timedelta(days=456)).isoformat()
                vt_note = "valid_to=filing+15 months (submissions history unavailable)"
        form = m.get("form") or o.get("form", "")
        rootf = m.get("root_form", "")
        if form.startswith("20-F") or "20-F" in rootf:
            stype = "20-F"
        elif form.startswith("10-K") or "10-K" in rootf:
            stype = "10-K"
        else:
            stype = "other"   # S-1 / F-1 / 10-Q / S-4 / F-4 / 424B4 (supplementary search); form is in source_page
        filename = o["doc_key"].split("__", 1)[1]
        if direction == "tw_supplier":
            src, dst, src_raw, dst_raw = tw, filer_node, printed, u["filer_name"]
        else:
            src, dst, src_raw, dst_raw = filer_node, tw, u["filer_name"], printed
        wt = ""
        if x["share"]:
            sb = (c.get("share_basis") or "").strip()
            if sb not in ("share_of_supplier_sales", "share_of_buyer_purchases"):
                sb = "share_of_supplier_sales" if direction == "tw_customer" else "share_of_buyer_purchases"
            wt = sb
        notes = [f"cik={cik}", f"filer={u['filer_name']}", filer_note, f"label={c['label']}",
                 f"tw_search_code={code}", f"printed={printed}", f"unit={x['uid']}", f"file_type={o['file_type'] or form}"]
        if tw_note:
            notes.append(tw_note)
        if vt_note:
            notes.append(vt_note)
        if wt:
            notes.append("weight in percent (0-100)")
        if x.get("note_o"):
            notes.append(x["note_o"])
        if c.get("note"):
            notes.append("classifier: " + norm_ws(c["note"])[:200])
        rows.append({
            "src": src, "dst": dst, "src_raw": src_raw, "dst_raw": dst_raw, "relation": "supplier_of",
            "directed": "Y", "weight": x["share"], "weight_type": wt, "confidence": x["ev"], "period": period,
            "valid_from": fd, "valid_to": vt, "source_type": stype,
            "source_ref": doc_url(cik, o["accession"], filename),
            "source_page": f"{o['file_type'] or form}; accession {o['accession']}",
            "snippet": x["key"][:400], "extracted_by": LLM, "verified": "none", "notes": "; ".join(n for n in notes if n)})
    problems.append(f"classified positive units not used: {dict(dropped)}")
    return rows, problems


# ------------------------------------------------------------------ supplier-list rows
OWNER_NAME = {"apple": ("Apple Inc.", "NASDAQ:AAPL")}


def list_rows(nodes, nd):
    eds = [e for e in read_csv(REL / "list_editions.csv") if e.get("use") == "Y"]
    owners = defaultdict(list)
    for e in eds:
        e["valid_from"] = e["published_date"] or e["first_capture"]
        owners[e["owner"]].append(e)
    owner_meta = {}
    p = REL / "list_owners.csv"
    if p.exists():
        for r in read_csv(p):
            owner_meta[r["owner"]] = (r["owner_name"], r["node_id"], r.get("ticker", ""))
    rows, problems = [], []
    for owner, es in owners.items():
        es.sort(key=lambda e: e["valid_from"])
        oname, onode, oticker = owner_meta.get(owner, (*OWNER_NAME.get(owner, (owner, "")), ""))
        if onode and onode not in nodes:
            onode_note = f"owner ticker={onode} (not in nodes.csv)"
            onode = ""
        else:
            onode_note = f"owner node={onode}" if onode else f"owner ticker={oticker or 'n/a'} (not in nodes.csv)"
        for i, e in enumerate(es):
            vt = es[i + 1]["valid_from"] if i + 1 < len(es) else ""
            llm = RAW / "lists" / owner / f"llm_{e['edition']}.csv"
            if not llm.exists():
                problems.append(f"missing {llm.relative_to(ROOT)}")
                continue
            metaf = RAW / "lists" / owner / f"{e['edition']}.meta.json"
            meta = json.loads(metaf.read_text(encoding="utf-8")) if metaf.exists() else {}
            txt = RAW / "lists" / owner / f"{e['edition']}.txt"
            text = norm_ws(txt.read_text(encoding="utf-8")).lower() if txt.exists() else ""
            llm_rows = read_csv(llm)
            tier = []
            tp = RAW / "lists" / owner / "tier.csv"
            if tp.exists():
                tier = [t for t in read_csv(tp) if t["edition"] == e["edition"]]

            def sub_tier(printed, code):
                """Lenovo: True if the Taiwanese company appears only in the 'Company / Manufactory' column under a
                different supplier's label (it is that supplier's subcontractor, not a direct Lenovo supplier)"""
                if not tier:
                    return False
                key = norm_ws(printed).lower()[:12]
                labels = {norm_ws(t["supplier_label"]) for t in tier
                          if key and key in norm_ws(t["company_text"]).lower()}
                if not labels:
                    return False
                for lab in labels:
                    first = lab.split()[0].lower() if lab.split() else ""
                    if not first or first in key or first in norm_ws(printed).lower():
                        return False
                    if any(code and r2.get("tw_code", "").strip() == code and first in r2["printed_name"].lower()
                           for r2 in llm_rows):
                        return False
                return True

            by_code = defaultdict(list)
            for r in llm_rows:
                code = (r.get("tw_code") or "").strip()
                printed = norm_ws(r["printed_name"])
                if text and printed.lower() not in text:
                    # the dump may print a shorter / line-wrapped form: keep the longest verbatim word prefix
                    words = printed.split()
                    pref = None
                    for k in range(len(words), 0, -1):
                        cand = " ".join(words[:k])
                        if cand.lower() in text and (k >= 2 or len(cand) >= 6):
                            pref = cand
                            break
                    if pref is None:
                        problems.append(f"{e['edition']}: printed name not found verbatim: {printed!r}")
                        continue
                    r = dict(r, printed_name=pref)
                if code and code not in nd and code not in nodes:
                    problems.append(f"{e['edition']}: code {code} not in name_dict/nodes ({printed})")
                    code = ""
                if sub_tier(printed, code):
                    problems.append(f"{e['edition']}: sub-tier (listed under another supplier) dropped: {printed!r}")
                    continue
                if (r.get("confidence") or "").strip().lower() == "low":
                    code = ""   # low-confidence mappings are kept unresolved
                key = code or f"raw:{printed}"
                by_code[key].append(r)
            for key, rs in sorted(by_code.items()):
                code = "" if key.startswith("raw:") else key
                printed_all = sorted({norm_ws(r["printed_name"]) for r in rs})
                first = sorted(rs, key=lambda r: int(r.get("page") or 9999))[0]
                rel_kinds = sorted({(r.get("relation") or "").strip() for r in rs})
                basis = " | ".join(sorted({norm_ws(r.get("mapping_basis", "")) for r in rs}))[:300]
                notes = [f"owner={oname}", onode_note, f"edition={e['edition']}",
                         f"printed={' | '.join(printed_all)[:300]}", f"relation_to_listed={','.join(rel_kinds)}",
                         f"mapping_basis={basis}",
                         f"valid_from_basis={e['published_basis'] or 'Wayback first capture'}"]
                snippet = f"{norm_ws(first['printed_name'])} {norm_ws(first.get('location_text', ''))}".strip()
                rows.append({
                    "src": code, "dst": onode, "src_raw": printed_all[0], "dst_raw": oname,
                    "relation": "supplier_of", "directed": "Y", "weight": "", "weight_type": "", "confidence": "B",
                    "period": f"{e['period']} list" if e["period"] else e["edition"],
                    "valid_from": e["valid_from"], "valid_to": vt, "source_type": "supplier_list",
                    "source_ref": meta.get("url") or e["wayback_url"] or e["official_url"],
                    "source_page": f"p.{first.get('page', '')}", "snippet": snippet[:400], "extracted_by": LLM,
                    "verified": "none", "notes": "; ".join(notes)})
    return rows, problems


# ------------------------------------------------------------------ write with stable ids
def row_key(r):
    return (r["source_type"], r["source_ref"], r["src_raw"], r["dst_raw"], r["relation"], r["period"])


def write_edges(rows):
    old = {}
    maxn = 0
    if EDGES.exists():
        for r in read_csv(EDGES):
            old[row_key(r)] = r["rel_id"]
            maxn = max(maxn, int(r["rel_id"].split("_")[1]))
    rows.sort(key=lambda r: (r["source_type"], r["valid_from"], r["src_raw"], r["dst_raw"], r["source_ref"]))
    seen = set()
    for r in rows:
        k = row_key(r)
        if k in seen:
            sys.exit(f"duplicate key {k}")
        seen.add(k)
        if k in old:
            r["rel_id"] = old[k]
        else:
            maxn += 1
            r["rel_id"] = f"OVS_{maxn:06d}"
    rows.sort(key=lambda r: r["rel_id"])
    with open(EDGES, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def cmd_edges(args):
    nodes, nd, _ = load_ref()
    rows, probs = [], []
    if (EDG / "classified").exists():
        r1, p1 = edgar_rows(nodes, nd)
        rows += r1
        probs += p1
    r2, p2 = list_rows(nodes, nd)
    rows += r2
    probs += p2
    write_edges(rows)
    c = Counter((r["source_type"], r["confidence"]) for r in rows)
    print("edges", len(rows), dict(c))
    print("resolved both ends:", sum(1 for r in rows if r["src"] and r["dst"]),
          "| TW end resolved:", sum(1 for r in rows if (r["src"] if r["source_type"] == "supplier_list" else (r["src"] or r["dst"]))))
    for p in probs[:60]:
        print("PROBLEM", p)
    print("problems:", len(probs))


# ------------------------------------------------------------------ coverage
def active(r, y):
    a, b = f"{y}-01-01", f"{y}-12-31"
    return r["valid_from"] <= b and (not r["valid_to"] or r["valid_to"] > a)


def has_price(nid, src_info, nd):
    if re.fullmatch(r"\d{4}", nid or ""):
        return nid in nd or src_info.get(nid, {}).get("price_source", "none") not in ("", "none")
    s = src_info.get(nid)
    return bool(s) and s.get("price_source", "none") not in ("", "none")


def cmd_coverage(args):
    nodes, nd, src_info = load_ref()
    t0 = sorted(n for n, r in nodes.items() if r["graph_tier"] == "T0")
    main = read_csv(ROOT / "edges.csv")
    any_main = {r["src"] for r in main} | {r["dst"] for r in main}
    zero = [c for c in t0 if c not in any_main]
    late = [c for c in t0 if c in any_main and not any(
        (r["src"] == c or r["dst"] == c) and r["valid_from"] <= "2024-12-31" for r in main)]
    ov = read_csv(EDGES)
    years = list(range(2013, 2025))

    def nbrs(c, y, mode):
        out = set()
        for r in ov:
            if not active(r, y):
                continue
            if r["src"] == c:
                other, other_raw = r["dst"], r["dst_raw"]
            elif r["dst"] == c:
                other, other_raw = r["src"], r["src_raw"]
            else:
                continue
            if mode == "priced" and other and has_price(other, src_info, nd):
                out.add(other)
            elif mode == "resolvable" and (other or "ticker=" in r["notes"]):
                out.add(other or other_raw)
        return out

    per = []
    for c in t0:
        row = {"code": c, "name": nodes[c]["name"], "baseline": "zero" if c in zero else ("late" if c in late else "has_2022_24")}
        first_p = first_r = ""
        for y in years:
            p = nbrs(c, y, "priced")
            rr = nbrs(c, y, "resolvable")
            row[f"p{y}"] = len(p)
            row[f"r{y}"] = len(rr)
            if p and not first_p:
                first_p = str(y)
            if rr and not first_r:
                first_r = str(y)
        row["first_year_priced"] = first_p
        row["first_year_resolvable"] = first_r
        row["n_rows"] = sum(1 for r in ov if r["src"] == c or r["dst"] == c)
        per.append(row)
    with open(REL / "coverage_t0.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(per[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(per)
    def main_priced(c, y):
        for r in main:
            if r["relation"] != "supplier_of" or not active(r, y):
                continue
            other = r["dst"] if r["src"] == c else (r["src"] if r["dst"] == c else None)
            if other and has_price(other, src_info, nd):
                return True
        return False

    with open(REL / "coverage_by_year.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["year", "t0_with_priced_neighbor", "t0_with_resolvable_neighbor", "zero83_with_priced",
                    "zero83_with_resolvable", "main_edges_only_priced", "main_or_overseas_priced",
                    "main_or_overseas_resolvable"])
        for y in years:
            mp = {r["code"] for r in per if main_priced(r["code"], y)}
            w.writerow([y, sum(1 for r in per if r[f"p{y}"]), sum(1 for r in per if r[f"r{y}"]),
                        sum(1 for r in per if r[f"p{y}"] and r["baseline"] == "zero"),
                        sum(1 for r in per if r[f"r{y}"] and r["baseline"] == "zero"),
                        len(mp), len(mp | {r["code"] for r in per if r[f"p{y}"]}),
                        len(mp | {r["code"] for r in per if r[f"r{y}"]})])
    print("T0", len(t0), "zero-edge baseline", len(zero), "late baseline", len(late), late)
    for line in open(REL / "coverage_by_year.csv", encoding="utf-8"):
        print(line.strip())
    gz = [r for r in per if r["baseline"] == "zero" and r["first_year_priced"]]
    print("zero-edge T0 that gained a priced neighbor (any year):", len(gz), [(r["code"], r["name"], r["first_year_priced"]) for r in gz])
    gr = [r for r in per if r["baseline"] == "zero" and r["first_year_resolvable"] and not r["first_year_priced"]]
    print("zero-edge T0 with only unresolved-but-ticker neighbors:", len(gr), [(r["code"], r["name"]) for r in gr])
    print("late 9:", [(r["code"], r["name"], r["first_year_priced"] or "-", r["first_year_resolvable"] or "-") for r in per if r["baseline"] == "late"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["edges", "coverage", "all"])
    args = ap.parse_args()
    if args.cmd in ("edges", "all"):
        cmd_edges(args)
    if args.cmd in ("coverage", "all"):
        cmd_coverage(args)


if __name__ == "__main__":
    main()
