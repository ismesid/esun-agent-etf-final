"""Append S1 (年報「主要原料之供應狀況」) disclosure rows from an LLM extraction JSON.

Input JSON (e.g. raw/sections/s1_pilot_extraction.json) holds, per reporter code, the table title and the
supplier names the extractor read from raw/sections/<code>_raw_material.txt. This script does NOT read
suppliers itself; it only
  1. checks every name, material and snippet part really occurs in the section text (whitespace-insensitive)
     -> a name the extractor mistyped or invented stops the run before anything is written,
  2. resolves counterparty_id by exact match against ref/name_dict.csv (no fuzzy matching),
  3. appends one row per (reporter, name) to disclosures.csv (append only, IDs continue from the max).

Usage:  py -3.14 -I -u append_raw_material_disclosures.py <extraction.json> [--year Y] [--dry-run] [--compare]

  --year Y    fiscal/report year of the annual reports (default 2025). Sections are read from
              raw/sections/ (2025) or raw/sections/FY<Y>/ (other years); the manifest is
              raw/annual_reports/FY<Y>/manifest.csv.
  --compare   regression mode (implies no write): do not complain about rows already in disclosures.csv,
              instead require every generated row to equal an existing row (all columns except
              disclosure_id).

A name may be written as a plain string or as {"name": ..., "verified_by": "image", "image": "<path>"}.
The latter (OCR cases only) skips the text-occurrence checks for that name (the image file must exist) and
adds ";ocr_image_read" to the row's notes. A group may also carry "materials_image": "<path>" when OCR
mangled the material words themselves (the image file must exist; the material check is skipped for that group).
An entry may carry "section_file": "<path relative to TZZ/圖譜資料>" to read the section text from a different file
(e.g. when the section cutter missed a table; the file must say where its text came from).
"""
import argparse
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # TZZ/圖譜資料
SECTIONS = ROOT / "raw" / "sections"
DICT = ROOT / "ref" / "name_dict.csv"
DISCLOSURES = ROOT / "disclosures.csv"

SUFFIX = re.compile(r"(股份有限公司|[(（]股[)）]公司)$")
SNIPPET_MAX = 150


def squash(s):
    """Remove every whitespace char (PDF text breaks names across lines)."""
    return re.sub(r"\s+", "", s)


def key(s):
    return " ".join(s.split()).lower()


def build_dict():
    keys = {}
    with open(DICT, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            full = r["name_full"].strip()
            for k in (r["name_short"].replace("*", ""), full, SUFFIX.sub("", full), r["name_en_short"]):
                if k.strip():
                    keys.setdefault(key(k), set()).add(r["code"])
    return keys


def resolve(raw, keys):
    """-> (code or '', status) with status in matched / none / ambiguous."""
    codes = set()
    for cand in (raw, SUFFIX.sub("", raw.strip())):
        # also try the NFKC form: PDF text layers print some CJK characters as compatibility ideographs (U+F900..)
        for c in (cand, unicodedata.normalize("NFKC", cand)):
            codes |= keys.get(key(c), set())
    if len(codes) == 1:
        return next(iter(codes)), "matched"
    if len(codes) > 1:
        return "", "ambiguous:" + "/".join(sorted(codes))
    return "", "none"


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("extraction")
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--compare", action="store_true")
    opt = ap.parse_args(argv)
    dry = opt.dry_run or opt.compare
    year = str(opt.year)
    sections = SECTIONS if opt.year == 2025 else SECTIONS / f"FY{year}"
    manifest_path = ROOT / "raw" / "annual_reports" / f"FY{year}" / "manifest.csv"
    data = json.loads(Path(opt.extraction).read_text(encoding="utf-8"))
    data = {k: v for k, v in data.items() if not k.startswith("_")}

    manifest = {}
    with open(manifest_path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            manifest[r["code"]] = r
    keys = build_dict()
    with open(DISCLOSURES, encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        header = rd.fieldnames
        existing = list(rd)
    next_id = max(int(r["disclosure_id"][1:]) for r in existing) + 1
    have = {(r["reporter_id"], r["counterparty_raw"], r["source_type"], r["report_year"]) for r in existing}

    rows, errors, stats = [], [], {}
    for code, comp in data.items():
        text_path = ROOT / comp["section_file"] if comp.get("section_file") else sections / f"{code}_raw_material.txt"
        text = squash(text_path.read_text(encoding="utf-8"))
        m = manifest[code]
        twse_name = m["filename"][len(code) + 1:]
        url = f"https://doc.twse.com.tw/server-java/t57sb01?step=9&kind=F&co_id={code}&filename={twse_name}"

        agg = {}  # name -> dict, insertion ordered
        for g in comp["groups"]:
            mat_img = bool(g.get("materials_image"))
            if mat_img and not (ROOT / g["materials_image"]).is_file():
                errors.append(f"{code}: materials_image file missing: {g['materials_image']!r}")
            for mat in g["materials"]:
                if squash(mat) not in text and not mat_img:
                    errors.append(f"{code}: material not in section text: {mat!r}")
            img_names = set()
            for n in g["names"]:
                if isinstance(n, dict):
                    if n.get("verified_by") != "image" or not (ROOT / n.get("image", "")).is_file():
                        errors.append(f"{code}: image-verified name needs an existing image file: {n!r}")
                    img_names.add(n["name"])
            for part in re.split(r"\||//", g["line"]):
                if (part.strip() and squash(part) not in text and not any(squash(n) in squash(part) for n in img_names)
                        and not (mat_img and squash(part) in {squash(m) for m in g["materials"]})):
                    errors.append(f"{code}: snippet part not in section text: {part!r}")
            for name in (n["name"] if isinstance(n, dict) else n for n in g["names"]):
                if name not in img_names and squash(name) not in text:
                    errors.append(f"{code}: name not in section text: {name!r}")
                if squash(name) not in squash(g["line"]):
                    errors.append(f"{code}: name not in its own snippet line: {name!r}")
                a = agg.setdefault(name, {"materials": [], "lines": [], "pages": set(), "anon": set(), "img": False})
                a["img"] |= name in img_names
                for mat in g["materials"]:
                    if mat not in a["materials"]:
                        a["materials"].append(mat)
                if g["line"] not in a["lines"]:
                    a["lines"].append(g["line"])
                a["pages"].add(g["page"])
                a["anon"].add(bool(g["anon"]))

        st = {"named": 0, "anon": 0, "resolved": 0, "ambiguous": [], "overridden": [], "generic": comp["generic_skipped"]}
        for name, a in agg.items():
            snippet = " // ".join(a["lines"])
            if len(snippet) > SNIPPET_MAX:
                errors.append(f"{code}: snippet too long ({len(snippet)}) for {name!r}")
            if len(a["pages"]) != 1 or len(a["anon"]) != 1:
                errors.append(f"{code}: {name!r} has inconsistent page/anon: {a['pages']} {a['anon']}")
                continue
            anon = next(iter(a["anon"]))
            cid, status = resolve(name, keys)
            if name in comp.get("no_resolve", {}):
                if cid:
                    st["overridden"].append((name, cid))
                cid, status = "", "overridden"
            elif status.startswith("ambiguous"):
                st["ambiguous"].append((name, status))
            if anon and cid:
                errors.append(f"{code}: anonymous name resolved to a code: {name!r}")
            if not opt.compare and (code, name, "annual_report_raw_material", year) in have:
                errors.append(f"{code}: already in disclosures.csv: {name!r}")
            st["anon" if anon else "named"] += 1
            st["resolved"] += bool(cid)
            rows.append({
                "reporter_id": code, "direction": "purchase_supplier", "counterparty_raw": name,
                "counterparty_id": cid, "is_anonymous": "Y" if anon else "N",
                "amount": "", "total_amount": "", "currency": "", "share_pct": "",
                "disclosure_basis": "named_list", "fiscal_year": year, "report_year": year,
                "announce_date": m["announce_date"], "rule_version": "", "table_title": comp["table_title"],
                "table_no": "", "source_type": "annual_report_raw_material", "source_url": url,
                "source_page": str(next(iter(a["pages"]))), "snippet": snippet, "file_sha256": m["sha256"],
                "extracted_by": "llm:claude-sonnet-5-5", "verified": "none", "correction_of": "",
                "notes": "原料：" + ";".join(a["materials"]) + (";ocr_image_read" if a["img"] else ""),
            })
        stats[code] = st

    for e in errors:
        print("ERROR", e)
    if errors:
        print(f"{len(errors)} error(s); nothing written")
        return 1

    if opt.compare:
        cols = [c for c in header if c != "disclosure_id"]
        pool = {}
        for r in existing:
            if r["source_type"] == "annual_report_raw_material" and r["report_year"] == year:
                pool.setdefault(tuple(r[c] for c in cols), []).append(r["disclosure_id"])
        miss = 0
        for r in rows:
            t = tuple(r[c] for c in cols)
            if pool.get(t):
                pool[t].pop()
            else:
                miss += 1
                print("COMPARE MISMATCH", r["reporter_id"], r["counterparty_raw"])
        left = sum(len(v) for v in pool.values())
        print(f"compare: {len(rows) - miss}/{len(rows)} generated rows identical to existing rows; "
              f"{left} existing report_year={year} S1 rows not covered by this input")
        return 1 if miss else 0

    for r in rows:
        r["disclosure_id"] = f"D{next_id:06d}"
        next_id += 1
    for code, st in stats.items():
        print(f"{code}: named={st['named']} anon={st['anon']} resolved={st['resolved']} generic_skipped={st['generic']}"
              f" ambiguous={st['ambiguous']} overridden={st['overridden']}")
    for r in rows:
        print(r["disclosure_id"], r["reporter_id"], r["counterparty_raw"], "->", r["counterparty_id"] or "-",
              r["is_anonymous"], r["notes"])
    if rows:
        print(f"{len(rows)} rows, {rows[0]['disclosure_id']}..{rows[-1]['disclosure_id']}")
    if dry:
        print("dry run: nothing written")
        return 0
    with open(DISCLOSURES, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\r\n")
        w.writerows(rows)
    print("appended", len(rows), "rows to", DISCLOSURES)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
