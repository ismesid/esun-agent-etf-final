"""Build ref/name_dict.csv (code, name_short, name_full, name_en_short, market) for name matching.

Sources (public OpenAPI, JSON):
  TWSE  https://openapi.twse.com.tw/v1/opendata/t187ap03_L          (listed companies)
  TPEx  https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O       (OTC companies)

Usage:  py -3.14 -I -u build_name_dict.py
Raw JSON copies go to raw/ref_src/ (git-ignored) so a run can be audited.
Python's ssl rejects some TW government cert chains, so HTTP goes through curl (verification ON).
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # TZZ/圖譜資料
SOURCES = [
    ("TWSE", "https://openapi.twse.com.tw/v1/opendata/t187ap03_L",
     dict(code="公司代號", short="公司簡稱", full="公司名稱", en="英文簡稱")),
    ("TPEx", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O",
     dict(code="SecuritiesCompanyCode", short="CompanyAbbreviation", full="CompanyName", en="Symbol")),
]
FIELDS = ["code", "name_short", "name_full", "name_en_short", "market"]


def fetch_json(url):
    r = subprocess.run(["curl", "-sS", "-m", "120", "-A", "Mozilla/5.0", "-H", "Accept: application/json", url],
                       capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError(f"curl failed rc={r.returncode} {r.stderr[:100]!r} for {url}")
    return r.stdout


def norm(s):
    # str.split() treats ASCII and full-width (U+3000) spaces alike: trims the ends and collapses
    # inner runs to one space (English names such as "LUCKY CEMENT" keep their single space).
    return " ".join((s or "").split())


def main():
    rows, seen = [], {}
    (ROOT / "raw" / "ref_src").mkdir(parents=True, exist_ok=True)
    for market, url, k in SOURCES:
        raw = fetch_json(url)
        (ROOT / "raw" / "ref_src" / f"{market}_{url.rsplit('/', 1)[1]}.json").write_bytes(raw)
        data = json.loads(raw.decode("utf-8-sig"))
        n = 0
        for d in data:
            code = norm(d[k["code"]])
            if not code:
                continue
            if code in seen:
                raise RuntimeError(f"code {code} appears in both {seen[code]} and {market}")
            seen[code] = market
            rows.append(dict(code=code, name_short=norm(d[k["short"]]), name_full=norm(d[k["full"]]),
                             name_en_short=norm(d[k["en"]]), market=market))
            n += 1
        print(f"{market}: {n} rows")
    rows.sort(key=lambda r: r["code"])
    out = ROOT / "ref" / "name_dict.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows -> {out}")


if __name__ == "__main__":
    sys.exit(main())
