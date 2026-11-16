"""Backfill phase A triage: which historical 「主要原料之供應狀況」 sections need LLM reading?

For every pool company and every year in 2024, 2023, 2022 compare the section text with the section of
the next later year (2024->2025, 2023->2024, 2022->2023) after normalization (NFKC, no whitespace,
control characters, page markers or "- 87 -" page footers). No LLM involved.

Writes raw/backfill/triage.csv (one row per code x year) and raw/backfill/triage_summary.md.

status
  identical   normalized text equals the next year's section (the named list can be reused later; the
              appender still verifies every name against the older text)
  changed     differs (similarity = difflib ratio on the normalized texts) or the next year has no
              section to compare with (similarity empty, note compare_unavailable:...)
  no_section  report downloaded but the cutter found no heading
  no_report   no report for that year (not listed yet / not in TWSE listing / download failed)
next_named_count  named (non-anonymous) suppliers extracted for the same company in the next year; known
              only for 2024 (FY2025 rows of disclosures.csv); empty for 2023/2022 (note next_year_not_extracted)
likely_still_generic (note) changed section whose FY2025 extraction has 0 named suppliers AND whose text has
              no Latin capitalized word (3+ letters), no listed-company short name (3+ chars) from
              ref/name_dict.csv and no raw name from ref/alias.csv (the reporter's own names excluded;
              ASCII names must match on word boundaries)

Usage:  py -3.14 -I -u triage_backfill.py
"""
import csv
import difflib
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # TZZ/圖譜資料
YEARS = (2024, 2023, 2022)
POOL = ROOT.parent / "候選池資料" / "主題候選池_AI硬體104家.csv"
OUT_DIR = ROOT / "raw" / "backfill"

MARKER = re.compile(r"=+\s*PAGE\s*\d+\s*=+")
FOOTER = re.compile(r"^[ \t]*[-—–－][ \t]*\d{1,4}[ \t]*[-—–－][ \t]*$", re.M)
DROP = re.compile(r"[\s\x00-\x1f\x7f]+")
LATIN_CAP = re.compile(r"(?<![A-Za-z])[A-Z][A-Za-z]{2,}")


def sections_dir(year):
    return ROOT / "raw" / "sections" if year == 2025 else ROOT / "raw" / "sections" / f"FY{year}"


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def strip_markers(text):
    """NFKC without page markers/footers; line structure kept."""
    t = unicodedata.normalize("NFKC", text)
    t = MARKER.sub("", t)
    return FOOTER.sub("", t)


def normalize(text):
    return DROP.sub("", strip_markers(text))


def load_manifest(year):
    path = ROOT / "raw" / "annual_reports" / f"FY{year}" / "manifest.csv"
    if not path.exists():
        return {}
    return {r["code"]: r for r in read_csv(path)}


def load_named_counts():
    """reporter -> number of distinct named (is_anonymous=N) suppliers from FY2025 annual-report
    raw-material disclosures in disclosures.csv (a reporter with none gets no entry -> 0 at the call site)."""
    names = {}
    for r in read_csv(ROOT / "disclosures.csv"):
        if r["source_type"] == "annual_report_raw_material" and r["is_anonymous"] == "N":
            names.setdefault(r["reporter_id"], set()).add(r["counterparty_raw"])
    return {k: len(v) for k, v in names.items()}


def load_known_names():
    """[(node_code, name, is_ascii)] for name_dict short names (>= 3 chars) and alias raw names, casefolded."""
    def prep(x):
        return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", x)).strip().casefold()

    known = []
    for r in read_csv(ROOT / "ref" / "name_dict.csv"):
        n = prep(r["name_short"].replace("*", ""))
        if len(DROP.sub("", n)) >= 3:
            known.append((r["code"], n, n.isascii()))
    for r in read_csv(ROOT / "ref" / "alias.csv"):
        n = prep(r["raw_name"])
        if n:
            known.append((r["node_id"], n, n.isascii()))
    return known


COMMON_ZH = set("的公司年度及與之為在有本業務產品")


def text_layer_note(pdf):
    """Why a downloaded report has no section. Some PDFs embed fonts with a private glyph->code mapping, so
    the text layer is gibberish (or empty for scanned files) and no heading can be matched; only OCR or
    reading the page images helps. A page counts as garbled when it has >= 80 non-ASCII characters and
    < 3% of them are common Chinese characters (normal Traditional Chinese text is ~10-20%)."""
    import fitz
    bad = 0
    with fitz.open(pdf) as doc:
        n = len(doc)
        for pg in doc:
            na = [c for c in pg.get_text("text") if ord(c) > 127]
            if len(na) >= 80 and sum(c in COMMON_ZH for c in na) / len(na) < 0.03:
                bad += 1
    return f"garbled_pages={bad}/{n}" + (";text_layer_garbled" if bad >= 3 else ";heading_not_found")


def generic_check(text, code, known):
    """-> list of reasons the text is NOT generic (empty list = likely still generic)."""
    flat = re.sub(r"\s+", " ", strip_markers(text))
    reasons = []
    if LATIN_CAP.search(flat):
        reasons.append("latin_word")
    flat_cf = flat.casefold()
    sq = DROP.sub("", flat_cf)
    for node, n, ascii_only in known:
        if node == code:  # the reporter's own name does not count
            continue
        if ascii_only:
            hit = re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", flat_cf)
        else:
            hit = DROP.sub("", n) in sq
        if hit:
            reasons.append("known_name:" + n)
            break
    return reasons


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pool = [(r["code"].strip(), r["name"].strip()) for r in read_csv(POOL)]
    manifests = {y: load_manifest(y) for y in YEARS}
    named = load_named_counts()
    known = load_known_names()

    rows = []
    for code, name in pool:
        for year in YEARS:
            row = dict(code=code, year=year, status="", section_chars="", compare_to_year=year + 1,
                       similarity="", next_named_count="", note="")
            notes = []
            m = manifests[year].get(code)
            pdf_ok = bool(m and m["status"].startswith("ok") and m["filename"]
                          and (ROOT / "raw" / "annual_reports" / f"FY{year}" / m["filename"]).exists())
            if not pdf_ok:
                row["status"] = "no_report"
                row["note"] = (m["status"].split(";")[0] if m else "no manifest row")
                rows.append(row)
                continue
            sec = sections_dir(year) / f"{code}_raw_material.txt"
            if not sec.exists():
                row["status"] = "no_section"
                row["note"] = text_layer_note(ROOT / "raw" / "annual_reports" / f"FY{year}" / m["filename"])
                rows.append(row)
                continue
            text = sec.read_text(encoding="utf-8")
            row["section_chars"] = len(text)
            nxt = sections_dir(year + 1) / f"{code}_raw_material.txt"
            if year == 2024:
                row["next_named_count"] = named.get(code, 0)
            else:
                notes.append("next_year_not_extracted")
            if nxt.exists():
                a, b = normalize(text), normalize(nxt.read_text(encoding="utf-8"))
                if a == b:
                    row["status"] = "identical"
                else:
                    row["status"] = "changed"
                    row["similarity"] = f"{difflib.SequenceMatcher(None, a, b, autojunk=False).ratio():.4f}"
            else:
                row["status"] = "changed"
                nm = manifests.get(year + 1, {}).get(code) if year + 1 != 2025 else {"status": "ok"}
                notes.append("compare_unavailable:next_year_" + ("no_section" if nm and nm["status"].startswith("ok") else "no_report"))
            if row["status"] == "changed" and named.get(code, 0) == 0 and not generic_check(text, code, known):
                # 2024: the comparison year (FY2025) is known to have 0 named suppliers -> likely_still_generic.
                # 2023/2022: comparison year not extracted; FY2025 having 0 named is only a weaker proxy.
                notes.append("likely_still_generic" if year == 2024 else "proxy_generic_fy2025_zero")
            row["note"] = ";".join(notes)
            rows.append(row)

    fields = ["code", "year", "status", "section_chars", "compare_to_year", "similarity", "next_named_count", "note"]
    with open(OUT_DIR / "triage.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    write_summary(rows, pool)
    print(f"wrote {len(rows)} rows to {OUT_DIR / 'triage.csv'}")
    return 0


def write_summary(rows, pool):
    statuses = ("identical", "changed", "no_section", "no_report")
    L = ["# 回補 A 階段分流摘要", "",
         "由 `scripts/triage_backfill.py` 產生；每個年度和**下一年**比（2024→2025、2023→2024、2022→2023），",
         "正規化 = NFKC、去空白／控制字元／頁碼標記。`section_chars` 為段落文字檔的字元數。", "",
         "## 1. 各年度 × 狀態（家數）", "",
         "| 年度 | " + " | ".join(statuses) + " | 其中 changed 且 likely_still_generic |",
         "|---|" + "---|" * (len(statuses) + 1)]
    for y in YEARS:
        ry = [r for r in rows if r["year"] == y]
        cells = [str(sum(r["status"] == s for r in ry)) for s in statuses]
        gen = sum(r["status"] == "changed" and "likely_still_generic" in r["note"] for r in ry)
        L.append(f"| FY{y} | " + " | ".join(cells) + f" | {gen} |")

    def chars(rs):
        return sum(int(r["section_chars"]) for r in rs)

    changed = [r for r in rows if r["status"] == "changed"]
    opt_b = [r for r in changed if "likely_still_generic" not in r["note"]]
    opt_c = [r for r in opt_b if "proxy_generic_fy2025_zero" not in r["note"]]
    L += ["", "## 2. 若要請 LLM 讀 changed 段落", "",
          "- (a) 全部 changed。",
          "- (b) 只讀 changed 中非 likely_still_generic 者。likely_still_generic 只標 FY2024（下一年 FY2025 已知 0 個具名",
          "  且全文沒有英文大寫字、上市櫃簡稱、alias 名稱）；FY2023/FY2022 的比較年度沒抽過，所以 (b) 不扣。",
          "- (c) 在 (b) 之上，再扣 FY2023/FY2022 中「FY2025 具名 0 家且全文同樣乾淨」的段落（proxy_generic_fy2025_zero，",
          "  較弱的代理判斷，只供估算省多少）。", "",
          "| 年度 | (a) 段數 | (a) 字元 | (b) 段數 | (b) 字元 | (c) 段數 | (c) 字元 |", "|---|---|---|---|---|---|---|"]
    for y in YEARS:
        a_ = [r for r in changed if r["year"] == y]
        b_ = [r for r in opt_b if r["year"] == y]
        c_ = [r for r in opt_c if r["year"] == y]
        L.append(f"| FY{y} | {len(a_)} | {chars(a_):,} | {len(b_)} | {chars(b_):,} | {len(c_)} | {chars(c_):,} |")
    L.append(f"| 合計 | {len(changed)} | {chars(changed):,} | {len(opt_b)} | {chars(opt_b):,} | {len(opt_c)} | {chars(opt_c):,} |")

    L += ["", "## 3. changed 的相似度分布（有比較對象者）", "",
          "| 年度 | ≥0.98 | 0.90–0.98 | 0.70–0.90 | <0.70 | 無比較對象 |", "|---|---|---|---|---|---|"]
    for y in YEARS:
        a = [r for r in changed if r["year"] == y]
        sims = [float(r["similarity"]) for r in a if r["similarity"]]
        L.append(f"| FY{y} | {sum(s >= .98 for s in sims)} | {sum(.90 <= s < .98 for s in sims)} | "
                 f"{sum(.70 <= s < .90 for s in sims)} | {sum(s < .70 for s in sims)} | "
                 f"{sum(not r['similarity'] for r in a)} |")

    names = dict(pool)
    L += ["", "## 4. 沒有年報或沒有段落的公司", "",
          "no_section 的原因記在 triage.csv 的 note：`text_layer_garbled` = PDF 內嵌字型的字碼對應錯誤（文字層是亂碼）或",
          "整份是掃描圖，抓不到標題，要 OCR 或直接讀頁面圖片；`heading_not_found` = 文字層正常卻沒有標題。", ""]
    for y in YEARS:
        nr = [r["code"] for r in rows if r["year"] == y and r["status"] == "no_report"]
        ns = [r["code"] for r in rows if r["year"] == y and r["status"] == "no_section"]
        L.append(f"- FY{y} no_report（{len(nr)}）：" + ("、".join(f"{c}{names[c]}" for c in nr) or "無"))
        gb = sum("text_layer_garbled" in r["note"] for r in rows if r["year"] == y and r["status"] == "no_section")
        L.append(f"- FY{y} no_section（{len(ns)}，其中文字層亂碼 {gb}）：" + ("、".join(f"{c}{names[c]}" for c in ns) or "無"))
    (OUT_DIR / "triage_summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
