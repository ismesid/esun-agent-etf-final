"""Merge the LLM-extracted §18 10% customer/supplier rows, normalise units, check the numbers, resolve names,
link code names across years (de-anonymisation) and write relations/annual_report/s18_rows.csv.

Input : raw/annual_report_rel/llm/s18/*.tsv   (spec: raw/annual_report_rel/specs/s18_spec.md)
Output: relations/annual_report/s18_rows.csv  (every numeric row, named and coded, plus NONE markers)

Checks per row
  share_calc  = amount / total * 100
  share_check = ok        printed share equals share_calc after rounding to the printed precision (+-0.6 / +-0.06)
                mismatch  otherwise (a misread digit, or a table whose total excludes something)
                no_total  total missing
De-anonymisation (資料格式.md rule 8)
  Within one reporter, direction and basis, a code row in report N for fiscal year N-1 is linked to the row of
  report N-1 for the same fiscal year when the amounts match: exact (|diff| <= 1 unit of the printed figure)
  -> confidence B; within 2% and the only candidate -> confidence C. Links are chained, so a code is named
  if any linked row is named. Cross-company: a coded customer of X is matched to company Y when Y's own
  supplier table names X with an amount within 3% for the same fiscal year and the match is unique -> C.
"""
import csv
import re
from collections import defaultdict

from annual_report_common import EXTRACTED_BY, OUTDIR, RAW, norm, reports, resolve, write_csv

UNIT = [("億", 1e8), ("百萬", 1e6), ("佰萬", 1e6), ("仟", 1e3), ("千", 1e3), ("萬", 1e4)]
FIELDS = ["row_id", "reporter", "report_year", "direction", "basis", "rank", "name_raw", "is_anonymous", "relation_raw",
          "fiscal_year", "period", "amount", "share_printed", "total", "unit", "currency", "amount_value", "total_value",
          "share_calc", "share_check", "resolved_id", "resolve_method", "deanon_id", "deanon_name", "deanon_confidence",
          "deanon_basis", "page", "snippet", "valid_from", "source_ref", "extracted_by", "llm_file"]


def num(s):
    s = (s or "").replace(",", "").replace(" ", "").replace("%", "").strip()
    s = s.replace("(", "-").replace(")", "")
    try:
        return float(s)
    except ValueError:
        return None


def unit_mult(unit):
    mult = 1.0
    for k, v in UNIT:
        if k in (unit or ""):
            mult = v
            break
    cur = "TWD"
    if re.search(r"(美元|美金|USD|US\$)", unit or "", re.I):
        cur = "USD"
    elif re.search(r"(人民幣|RMB|CNY)", unit or "", re.I):
        cur = "CNY"
    return mult, cur


def load():
    rows = []
    for f in sorted((RAW / "llm" / "s18").glob("*.tsv")):
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                if not r.get("reporter"):   # v2 used FY2018+ only; v4 uses FY2012-FY2025 (v2 output in _backup_v2_20261018/)
                    continue
                r = {k: (v or "").strip() for k, v in r.items() if k}
                r["llm_file"] = f.name
                if "NONE" in (r.get("name_raw"), r.get("rank"), r.get("basis")):   # misaligned NONE marker
                    r.update(name_raw="NONE", rank="", basis="" if r.get("basis") == "NONE" else r.get("basis", ""))
                rows.append(r)
    # a table may have been extracted twice (pilot + batch): keep the first file's rows per (report, direction)
    first = {}
    for r in rows:
        first.setdefault((r["reporter"], r["report_year"], r["direction"]), r["llm_file"])
    return [r for r in rows if first[(r["reporter"], r["report_year"], r["direction"])] == r["llm_file"]]


def check(r):
    a, t, p = num(r["amount"]), num(r["total"]), num(r["share_printed"])
    if a is None or not t:
        return "", "no_total"
    calc = a / t * 100
    if p is None:
        return round(calc, 4), "no_printed"
    dec = len(r["share_printed"].split(".")[1]) if "." in r["share_printed"] else 0
    tol = 0.6 if dec == 0 else 0.06 if dec == 1 else 0.006 + 0.005
    return round(calc, 4), ("ok" if abs(calc - p) <= tol else "mismatch")


def fy(period):
    m = re.match(r"^(\d{4})", period or "")
    return m.group(1) if m else ""


def main():
    rep = reports()
    rows = load()
    out = []
    for i, r in enumerate(sorted(rows, key=lambda r: (r["reporter"], r["report_year"], r["direction"], r.get("basis", ""),
                                                     r.get("period", ""), r.get("rank", ""), r["name_raw"])), 1):
        meta = rep[(r["reporter"], r["report_year"])]
        mult, cur = unit_mult(r.get("unit", ""))
        a, t = num(r.get("amount")), num(r.get("total"))
        calc, chk = check(r) if r["name_raw"] != "NONE" else ("", "")
        nid, how = ("", "") if r.get("is_anonymous") == "Y" or r["name_raw"] == "NONE" else resolve(r["name_raw"])
        out.append(dict(row_id=f"R{i:05d}", reporter=r["reporter"], report_year=r["report_year"], direction=r["direction"],
                        basis=r.get("basis", ""), rank=r.get("rank", ""), name_raw=r["name_raw"],
                        is_anonymous=r.get("is_anonymous", ""), relation_raw=r.get("relation", ""),
                        fiscal_year=fy(r.get("period", "")), period=r.get("period", ""), amount=r.get("amount", ""),
                        share_printed=r.get("share_printed", ""), total=r.get("total", ""), unit=r.get("unit", ""),
                        currency=cur, amount_value=(a * mult if a is not None else ""),
                        total_value=(t * mult if t is not None else ""), share_calc=calc, share_check=chk,
                        resolved_id=nid, resolve_method=how, deanon_id="", deanon_name="", deanon_confidence="",
                        deanon_basis="", page=r.get("page", ""), snippet=r.get("snippet", ""),
                        valid_from=meta["announce_date"], source_ref=meta["url"],
                        # manual_*.tsv: tables transcribed by the coordinating model (Opus) from the page text
                        extracted_by=("llm:claude-opus-5-5" if r["llm_file"].startswith("manual_") else EXTRACTED_BY),
                        llm_file=r["llm_file"]))
    deanon(out)
    write_csv(OUTDIR / "s18_rows.csv", out, FIELDS)
    import collections
    data = [r for r in out if r["name_raw"] != "NONE"]
    print("rows", len(out), "numeric", len(data), "NONE markers", len(out) - len(data))
    print("named", sum(r["is_anonymous"] != "Y" for r in data), "coded", sum(r["is_anonymous"] == "Y" for r in data))
    print("share_check", collections.Counter(r["share_check"] for r in data))
    print("named resolved", sum(1 for r in data if r["resolved_id"]), "of", sum(r["is_anonymous"] != "Y" for r in data))
    print("coded de-anonymised", collections.Counter(r["deanon_confidence"] for r in data if r["is_anonymous"] == "Y"))


# ------------------------------------------------------------------ de-anonymisation
def deanon(rows):
    data = [r for r in rows if r["name_raw"] != "NONE" and r["amount_value"] != "" and r["fiscal_year"]
            and not re.search(r"Q", r["period"])]
    by_id = {r["row_id"]: r for r in data}
    # entity = (reporter, direction, basis, report_year, name_raw); rows of one entity share a name in one report
    ent_rows = defaultdict(list)
    for r in data:
        ent_rows[(r["reporter"], r["direction"], r["basis"], r["report_year"], r["name_raw"])].append(r)
    # union-find over entities
    parent = {e: e for e in ent_rows}

    def find(e):
        while parent[e] != e:
            parent[e] = parent[parent[e]]
            e = parent[e]
        return e

    link_info = {}
    groups = defaultdict(list)
    for e in ent_rows:
        groups[(e[0], e[1], e[2])].append(e)
    for key, ents in groups.items():
        years = sorted({e[3] for e in ents})
        for y in years:
            prev = str(int(y) - 1)
            cur_ents = [e for e in ents if e[3] == y]
            prev_ents = [e for e in ents if e[3] == prev]
            if not prev_ents:
                continue
            for e in cur_ents:
                r = next((x for x in ent_rows[e] if x["fiscal_year"] == prev), None)
                if r is None:
                    continue
                a = float(r["amount_value"])
                cands = []
                for pe in prev_ents:
                    pr = next((x for x in ent_rows[pe] if x["fiscal_year"] == prev), None)
                    if pr is None:
                        continue
                    b = float(pr["amount_value"])
                    unit = max(float(r["amount_value"]) / max(num(r["amount"]) or 1, 1), 1)
                    diff = abs(a - b)
                    rel = diff / max(abs(a), abs(b), 1)
                    # was the prior-year column restated (its table total differs between the two reports)?
                    t_now, t_prev = float(r["total_value"] or 0), float(pr["total_value"] or 0)
                    restated = t_now and t_prev and abs(t_now - t_prev) / max(t_now, t_prev) > 0.01
                    if diff <= unit + 1e-6:
                        cands.append((0, rel, pe))
                    elif rel <= 0.02:
                        cands.append((1, rel, pe))
                    elif restated and rel <= 0.15:
                        cands.append((2, rel, pe))
                exact = [c for c in cands if c[0] == 0]
                near = [c for c in cands if c[0] == 1]
                if len(exact) == 1:
                    pick = exact
                elif not exact and len(near) == 1 and len(cands) == 1:
                    pick = near
                elif not exact and not near and len(cands) == 1:
                    pick = cands          # restated column: unique candidate within 15%
                else:
                    pick = []
                if len(pick) == 1:
                    grade, rel, pe = pick[0]
                    parent[find(e)] = find(pe)
                    link_info[(e, pe)] = ("B" if grade == 0 else "C",
                                          ("（前一年度欄經重編，總額不同，只能近似）" if grade == 2 else "") +
                                          f"金額連結 FY{y}年報 {e[4]} 的 {prev} 欄 = FY{prev}年報 {pe[4]} 的 {prev} 欄"
                                          f"（{r['amount']} vs {next(x for x in ent_rows[pe] if x['fiscal_year'] == prev)['amount']}，差 {rel:.2%}）")
    # name each component by its named members (must be a single resolved id)
    comp = defaultdict(list)
    for e in ent_rows:
        comp[find(e)].append(e)
    for root, members in comp.items():
        named = {(ent_rows[m][0]["resolved_id"], m[4]) for m in members if ent_rows[m][0]["is_anonymous"] != "Y"}
        if len(members) < 2 or not named:
            continue
        ids = {n[0] for n in named}
        if len(ids) != 1:
            continue
        nid, nname = next(iter(named))
        grades = [link_info[k][0] for k in link_info if k[0] in members or k[1] in members]
        conf = "C" if "C" in grades else "B"
        basis = "; ".join(link_info[k][1] for k in link_info if k[0] in members or k[1] in members)
        for m in members:
            for r in ent_rows[m]:
                if r["is_anonymous"] == "Y":
                    r.update(deanon_id=nid, deanon_name=nname, deanon_confidence=conf, deanon_basis=basis[:900])
    cross_company(data)


def cross_company(data):
    """X's coded customer (X sales) <-> Y's named supplier X (Y purchases), same fiscal year, within 3%."""
    named_sup = defaultdict(list)   # (supplier_id, fiscal_year) -> rows of buyers' purchase tables naming it
    named_cus = defaultdict(list)   # (customer_id, fiscal_year) -> rows of sellers' sales tables naming it
    for r in data:
        if r["is_anonymous"] != "Y" and r["resolved_id"]:
            if r["direction"] == "purchase_supplier":
                named_sup[(r["resolved_id"], r["fiscal_year"])].append(r)
            else:
                named_cus[(r["resolved_id"], r["fiscal_year"])].append(r)
    for r in data:
        if r["is_anonymous"] != "Y" or r["deanon_id"] or r["currency"] != "TWD":
            continue
        pool = named_sup if r["direction"] == "sales_customer" else named_cus
        cands = [x for x in pool.get((r["reporter"], r["fiscal_year"]), []) if x["currency"] == "TWD"]
        hits = [x for x in cands if abs(float(x["amount_value"]) - float(r["amount_value"]))
                / max(float(x["amount_value"]), float(r["amount_value"])) <= 0.03]
        if len(hits) == 1 and hits[0]["reporter"] != r["reporter"]:
            x = hits[0]
            r.update(deanon_id=x["reporter"], deanon_name=f"(reporter {x['reporter']})", deanon_confidence="C",
                     deanon_basis=f"對方揭露反向對帳：{x['reporter']} FY{x['report_year']}年報將 {r['reporter']} 列為具名"
                                  f"{'供應商' if r['direction'] == 'sales_customer' else '客戶'}，{x['fiscal_year']} 金額 {x['amount']}"
                                  f" vs 本列 {r['amount']}（差 {abs(float(x['amount_value']) - float(r['amount_value'])) / max(float(x['amount_value']), float(r['amount_value'])):.2%}）")


if __name__ == "__main__":
    main()
