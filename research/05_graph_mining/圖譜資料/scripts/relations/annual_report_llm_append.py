"""Append rows written by an LLM extraction agent to its TSV output, one packet at a time.

The agent pipes rows on stdin with the broken bar '¦' as the field separator (typing real tabs is error-prone);
this script converts them to tabs, checks the field count against the section's header, writes the header when
the file is new, and appends. Rows with the wrong field count are rejected (printed) and nothing is written.

Usage:  python annual_report_llm_append.py <section> <output.tsv>   < rows.txt
        section: s18 | rp | ct | aff
"""
import sys
from pathlib import Path

HEADERS = {
    "s18": "reporter report_year direction basis rank name_raw is_anonymous relation period amount share_printed total unit page snippet",
    "rp": "reporter report_year table company_raw counterparty_raw relationship flow account amount pct unit page snippet",
    "ct": "reporter report_year contract_type counterparty_raw category provider start end content page snippet",
    "aff": "reporter report_year section affiliate_raw relation_desc direction pct_direct pct_combined page snippet",
}


def main():
    sys.stdin.reconfigure(encoding="utf-8")   # Windows would otherwise decode with the locale code page
    section, out = sys.argv[1], Path(sys.argv[2])
    header = HEADERS[section].split()
    rows, bad = [], []
    for line in sys.stdin.read().splitlines():
        if not line.strip():
            continue
        f = [x.strip().replace("\t", " ") for x in line.split("¦")]
        if f[0] == "reporter":
            continue
        (rows if len(f) == len(header) else bad).append(f)
    if bad:
        print(f"REJECTED: {len(bad)} row(s) do not have {len(header)} fields; nothing written. First: {bad[0]}")
        sys.exit(1)
    new = not out.exists()
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "a", encoding="utf-8", newline="") as fh:
        if new:
            fh.write("\t".join(header) + "\n")
        for f in rows:
            fh.write("\t".join(f) + "\n")
    print(f"appended {len(rows)} row(s) to {out}")


if __name__ == "__main__":
    main()
