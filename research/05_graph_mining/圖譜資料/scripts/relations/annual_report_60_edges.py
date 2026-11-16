"""Build relations/annual_report/edges.csv from the §18 rows and the related-party trade schedules.

supplier_of (source_type annual_report_s18)
  * named counterparty with an amount           -> confidence A, weight = amount / total * 100
  * code name linked to a named / resolved one   -> confidence B (exact amount link) or C (approximate / cross-company)
  sales_customer table: src = reporter, dst = customer,  weight_type = share_of_supplier_sales
  purchase_supplier   : src = supplier, dst = reporter, weight_type = share_of_buyer_purchases
  weight uses the report's own fiscal year; if the counterparty only appears in the prior-year column the prior
  year is used (noted). When a report gives both 合併 and 個體 tables, the 合併 rows are used.
related_party_trade (source_type related_party_note)
  * from 「與關係人進、銷貨…」 and 「母子公司間業務關係及重要交易往來」: src = seller, dst = buyer, weight = amount (TWD)
  * a pair reported from both sides (A 銷貨 to B and B 進貨 from A) is kept once (the seller's line)
contract (source_type other; 年報「重要契約」)
  * one edge per (report, counterparty, category); src = provider (seller / lender / lessor / licensor / contractor /
    insurer), dst = the other party; joint ventures and cooperation without a provider are undirected (src < dst)
valid_from = the report's upload date; valid_to = the upload date of the same reporter's next report (empty for the latest).
"""
import csv
import re
from collections import defaultdict

from annual_report_common import EXTRACTED_BY, OUTDIR, RAW, read_csv, reports, resolve, write_csv

FIELDS = ["rel_id", "src", "dst", "src_raw", "dst_raw", "relation", "directed", "weight", "weight_type", "confidence",
          "period", "valid_from", "valid_to", "source_type", "source_ref", "source_page", "snippet", "extracted_by",
          "verified", "notes"]


def next_report_date():
    rep = reports()
    by_code = defaultdict(list)
    for (code, ry), r in rep.items():
        by_code[code].append((int(ry), r["announce_date"]))
    nxt = {}
    for code, lst in by_code.items():
        lst.sort()
        for i, (y, d) in enumerate(lst):
            # first later report that became public strictly after this one (a few reports were re-uploaded out of order)
            later = [d2 for _, d2 in lst[i + 1:] if d2 > d]
            if later:
                nxt[(code, str(y))] = later[0]
    return nxt


def s18_edges(nxt):
    rows = [r for r in read_csv(OUTDIR / "s18_rows.csv") if r["name_raw"] != "NONE" and r["amount_value"]]
    # prefer 合併 when a report has both 合併 and 個體 tables for a direction
    bases = defaultdict(set)
    for r in rows:
        bases[(r["reporter"], r["report_year"], r["direction"])].add(r["basis"])
    rows = [r for r in rows if not ("合併" in bases[(r["reporter"], r["report_year"], r["direction"])] and r["basis"] == "個體")]
    groups = defaultdict(list)
    for r in rows:
        if re.search(r"Q", r["period"]):
            continue
        if not r["name_raw"].strip():   # the printed name cell is blank (3680 FY2014): no counterparty to link
            continue
        if r["is_anonymous"] == "Y" and not (r["deanon_id"] or r["deanon_name"]):
            continue
        groups[(r["reporter"], r["report_year"], r["direction"], r["name_raw"])].append(r)
    out = []
    for (rep_code, ry, direction, name), rs in sorted(groups.items()):
        cur = [r for r in rs if r["fiscal_year"] == ry]
        prior = [r for r in rs if r["fiscal_year"] == str(int(ry) - 1)]
        use = (cur or prior)[0]
        anon = use["is_anonymous"] == "Y"
        cp_id = use["deanon_id"] if anon else use["resolved_id"]
        cp_raw = (f"{name}（={use['deanon_name']}）" if anon else name)
        if cp_id == rep_code:
            continue
        weight = use["share_calc"] or use["share_printed"]
        notes = []
        if not cur:
            notes.append(f"本年度（{ry}）未列或低於門檻，權重取前一年度 {use['fiscal_year']}")
        notes.append(f"金額 {use['amount']} {use['unit']}／總額 {use['total']}；印出占比 {use['share_printed']}%；檢核 {use['share_check']}")
        if use["relation_raw"]:
            notes.append(f"與發行人之關係：{use['relation_raw']}")
        if anon:
            notes.append(f"代號去匿名（{use['deanon_confidence']}）：{use['deanon_basis']}")
        if direction == "sales_customer":
            src, dst, src_raw, dst_raw, wt = rep_code, cp_id, rep_code, cp_raw, "share_of_supplier_sales"
        else:
            src, dst, src_raw, dst_raw, wt = cp_id, rep_code, cp_raw, rep_code, "share_of_buyer_purchases"
        out.append(dict(src=src, dst=dst, src_raw=src_raw, dst_raw=dst_raw, relation="supplier_of", directed="Y",
                        weight=weight, weight_type=wt, confidence=(use["deanon_confidence"] if anon else "A"),
                        period=f"FY{use['fiscal_year']}", valid_from=use["valid_from"], valid_to=nxt.get((rep_code, ry), ""),
                        source_type="annual_report_s18", source_ref=use["source_ref"], source_page=use["page"],
                        snippet=use["snippet"], extracted_by=use["extracted_by"], verified="none", notes="；".join(notes),
                        _row_ids=";".join(r["row_id"] for r in rs)))
    return out


UNIT = [("百萬", 1e6), ("佰萬", 1e6), ("仟", 1e3), ("千", 1e3), ("萬", 1e4)]
# Account filter: keep only supply-type lines. The schedules mix in interest, fees, commissions, rent, insurance,
# royalty and expense lines (group schedule 格式五之九) that are not goods or services supplied.
TRADE_ACCT = re.compile(r"(銷貨|進貨|營業收入|營業成本|勞務收入|勞務成本|配送收入|加工費|加工收入)")
NON_TRADE = re.compile(r"(其他營業收入|其他業務|淨收益|淨損益|利息|手續費|佣金|保費|保險|權利金|租|費用|折舊|資訊服務|技術服務|其他收入)")
GOODS_ACCT = re.compile(r"(銷貨|進貨)")                  # goods lines win over service lines for the same pair
FOREIGN = re.compile(r"(美金|美元|USD|人民幣|RMB|CNY|歐元|EUR|日圓|日元|JPY|港幣|HKD|韓元|KRW|英鎊|GBP)", re.I)


def rp_edges(nxt):
    rep = reports()
    rows = []
    for f in sorted((RAW / "llm" / "rp").glob("*.tsv")):
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                if r.get("reporter") and r.get("counterparty_raw") and r.get("amount"):
                    rows.append({k: (v or "").strip() for k, v in r.items() if k})
    out, seen = [], {}
    rows.sort(key=lambda r: not GOODS_ACCT.search(r.get("account", "")))      # stable: goods lines first
    for r in rows:
        # trade lines only (account filter): the LLM pass also kept interest, fee, rent, expense lines
        acct = r.get("account", "")
        if not TRADE_ACCT.search(acct) or NON_TRADE.search(acct):
            continue
        try:
            amt = float(r["amount"].replace(",", "").replace("$", "").replace("(", "-").replace(")", ""))
        except ValueError:
            continue
        unit = r.get("unit", "")
        mult = next((v for k, v in UNIT if k in unit), 1.0)
        # weight is amount_twd: keep the edge but leave the weight empty when the amount cannot be read as TWD
        if FOREIGN.search(unit):
            weight, wtype, wnote = "", "", f"金額幣別為「{unit}」，未換算新台幣，權重留空"
        elif not any(k in unit for k in ("元", "仟", "千")):
            weight, wtype, wnote = "", "", "頁面未印出可用的金額單位，權重留空"
        else:
            weight, wtype, wnote = round(amt * mult), "amount_twd", ""
        code, ry = r["reporter"], r["report_year"]
        company = r["company_raw"]
        comp_id = code if re.fullmatch(r"(本公司|本行|本集團|母公司)", company) else resolve(company)[0]
        cp_id = code if re.fullmatch(r"(本公司|本行|母公司)", r["counterparty_raw"]) else resolve(r["counterparty_raw"])[0]
        if r["flow"] == "銷貨":
            s, d, s_raw, d_raw = comp_id, cp_id, company, r["counterparty_raw"]
        elif r["flow"] == "進貨":
            s, d, s_raw, d_raw = cp_id, comp_id, r["counterparty_raw"], company
        else:
            continue
        if s and d and s == d:
            continue
        key = (code, ry, s or s_raw, d or d_raw)
        meta = rep[(code, ry)]
        e = dict(src=s, dst=d, src_raw=s_raw, dst_raw=d_raw, relation="related_party_trade", directed="Y",
                 weight=weight, weight_type=wtype, confidence="A", period=f"FY{ry}",
                 valid_from=meta["announce_date"], valid_to=nxt.get((code, ry), ""), source_type="related_party_note",
                 source_ref=meta["url"], source_page=r.get("page", ""), snippet=r.get("snippet", ""),
                 extracted_by=EXTRACTED_BY, verified="none",
                 notes=f"{'格式五之七 與關係人進銷貨' if r['table'] == 'rp_trade' else '格式五之九 母子公司間業務往來'}；"
                       f"{company} {r['flow']} {r['amount']} {unit}；科目：{acct}；關係：{r.get('relationship', '')}；"
                       f"占比 {r.get('pct', '')}%；集團內交易，不等於外部需求" + (f"；{wnote}" if wnote else ""),
                 _acct=acct)
        if key in seen:
            # same pair from the other side (or both tables): keep the seller's line, else the larger amount
            old = seen[key]
            if (r["flow"] == "銷貨" and "進貨" in old["notes"].split("；")[1]
                    and (GOODS_ACCT.search(acct) or not GOODS_ACCT.search(old["_acct"]))):
                seen[key] = e
            continue
        seen[key] = e
    out = list(seen.values())
    return out


CT_CAT = {"purchase": "採購", "sales": "銷售", "outsourcing": "代工", "construction": "工程", "loan": "借款／授信",
          "lease": "租賃", "license": "授權／技術合作", "insurance": "保險", "investment": "投資／合資",
          "service": "服務／委外", "other": "其他"}


def ct_edges(nxt):
    """年報「重要契約」: contract edges, src = the provider (seller, lender, lessor, licensor, contractor, insurer)."""
    rep = reports()
    rows = []
    for f in sorted((RAW / "llm" / "ct").glob("*.tsv")):
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh, delimiter="	"):
                if r.get("reporter") and r.get("counterparty_raw"):
                    rows.append({k: (v or "").strip() for k, v in r.items() if k})
    out, seen = [], set()
    for r in rows:
        code, ry, cp_raw = r["reporter"], r["report_year"], r["counterparty_raw"]
        if (code, ry) not in rep or re.fullmatch(r"(本公司|本行|本集團)", cp_raw):
            continue
        cp, _ = resolve(cp_raw)
        if cp == code:
            continue
        prov = r.get("provider", "")
        if prov == "counterparty":
            s, d, s_raw, d_raw, directed = cp, code, cp_raw, code, "Y"
        elif prov == "reporter":
            s, d, s_raw, d_raw, directed = code, cp, code, cp_raw, "Y"
        else:   # mutual: undirected, src < dst
            a, b = sorted([(code, code), (cp or cp_raw, cp_raw)])
            s, d, s_raw, d_raw, directed = (a[0] if a[0] == code or cp else ""), (b[0] if b[0] == code or cp else ""), a[1], b[1], "N"
        cat = r.get("category", "other")
        key = (code, ry, s or s_raw, d or d_raw, cat)
        if key in seen:
            continue
        seen.add(key)
        meta = rep[(code, ry)]
        out.append(dict(src=s, dst=d, src_raw=s_raw, dst_raw=d_raw, relation="contract", directed=directed, weight="",
                        weight_type="", confidence="B", period=f"FY{ry}", valid_from=meta["announce_date"],
                        valid_to=nxt.get((code, ry), ""), source_type="other", source_ref=meta["url"],
                        source_page=r.get("page", ""), snippet=r.get("snippet", ""), extracted_by=EXTRACTED_BY,
                        verified="none",
                        notes=f"年報「重要契約」；細類 {cat}（{CT_CAT.get(cat, cat)}）；契約性質 {r.get('contract_type', '')}；"
                              f"期間 {r.get('start', '')}~{r.get('end', '')}；{r.get('content', '')}"))
    return out


def check(rows):
    """format rules of relations/README.md"""
    req = ["rel_id", "src_raw", "dst_raw", "relation", "directed", "confidence", "period", "valid_from", "source_type",
           "source_ref", "extracted_by", "verified"]
    ids = [r["rel_id"] for r in rows]
    assert len(ids) == len(set(ids)), "duplicate rel_id"
    for r in rows:
        miss = [k for k in req if not str(r.get(k, "")).strip()]
        assert not miss, (r["rel_id"], miss)
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["valid_from"]), r
        assert r["directed"] in ("Y", "N") and r["confidence"] in "ABCD", r
        if r["directed"] == "N" and r["src"] and r["dst"]:
            assert r["src"] < r["dst"], r
        assert r["snippet"] and r["source_page"], (r["rel_id"], "disclosure rows need snippet and source_page")


def main():
    nxt = next_report_date()
    s18 = s18_edges(nxt)
    rp = rp_edges(nxt)
    ct = ct_edges(nxt)
    for i, e in enumerate(s18, 1):
        e["rel_id"] = f"S18_{i:06d}"
    for i, e in enumerate(sorted(rp, key=lambda e: (e["valid_from"], e["src_raw"], e["dst_raw"])), 1):
        e["rel_id"] = f"RPT_{i:06d}"
    for i, e in enumerate(sorted(ct, key=lambda e: (e["valid_from"], e["src_raw"], e["dst_raw"])), 1):
        e["rel_id"] = f"CTR_{i:06d}"
    allr = s18 + rp + ct
    vs = OUTDIR / "verify_sample.csv"
    spot = {r["task_id"][2:] for r in read_csv(vs) if r["task_id"].startswith("E:")} if vs.exists() else set()
    for e in allr:
        if e["rel_id"] in spot:
            e["verified"] = "spot"
    check(allr)
    write_csv(OUTDIR / "edges.csv", allr, FIELDS)
    import collections
    print("supplier_of", len(s18), collections.Counter(e["confidence"] for e in s18),
          "both ends resolved", sum(1 for e in s18 if e["src"] and e["dst"]))
    print("related_party_trade", len(rp), "both ends resolved", sum(1 for e in rp if e["src"] and e["dst"]))
    print("contract", len(ct), "both ends resolved", sum(1 for e in ct if e["src"] and e["dst"]),
          collections.Counter(e["notes"].split("；")[1] for e in ct).most_common(12))


if __name__ == "__main__":
    main()
