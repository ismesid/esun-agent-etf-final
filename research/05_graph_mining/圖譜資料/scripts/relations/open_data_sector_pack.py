"""Build the evidence pack used to map companies to IO sectors (company_sector.csv).

For every target company (T0 150 + T1 Taiwan-listed, see open_data_common.target_companies):
- MOPS company profile (t05st03: 主要經營業務 mainBusiness, 產業類別, 上市日期 listingDate / 上櫃日期 OTCDate), cached as JSON in
  raw/open_data/mops_profile/<code>.json (POST https://mops.twse.com.tw/mops/api/t05st03, >= 3 s apart);
- an excerpt of the latest annual-report business section already extracted by the text_peer source
  (raw/text_peer/text/FY<year>/<code>.txt, read-only), centred on 主要產品/營業比重.

Writes raw/open_data/sector_map/pack/companies.csv and pack/<code>.txt, plus the IO sector lists
(sectors_110_163.txt with the official scope text, sectors_095_52.txt) that the mapping step uses.

Usage:  python -I scripts/relations/open_data_sector_pack.py
"""
import json
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import RAW, ROOT, log, target_companies, write_csv  # noqa: E402

MOPS_API = "https://mops.twse.com.tw/mops/api/t05st03"
PROFILE_DIR = RAW / "mops_profile"
PACK = RAW / "sector_map" / "pack"
TEXT_DIR = ROOT / "raw" / "text_peer" / "text"
GAP = 3.2

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Mozilla/5.0 (research; TZZ data-mining course project)",
                        "Origin": "https://mops.twse.com.tw", "Referer": "https://mops.twse.com.tw/mops/",
                        "Content-Type": "application/json"})


def profile(code):
    p = PROFILE_DIR / f"{code}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    for attempt in range(5):
        time.sleep(GAP)
        try:
            r = SESSION.post(MOPS_API, json={"companyId": code}, timeout=60)
            d = r.json()
            if r.status_code == 200 and d.get("code") == 200:
                p.parent.mkdir(parents=True, exist_ok=True)
                env = {"url": MOPS_API, "body": {"companyId": code},
                       "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"), "payload": d}
                p.write_text(json.dumps(env, ensure_ascii=False), encoding="utf-8")
                return env
            log(f"{code}: code={d.get('code')} {d.get('message')}")
        except (requests.RequestException, ValueError) as e:
            log(f"{code}: {e}")
        time.sleep(10 * (attempt + 1))
    return None


def val(env, key):
    try:
        return (env["payload"]["result"][key]["value"] or "").strip()
    except (KeyError, TypeError):
        return ""


def excerpt(code, limit=3500):
    for fy in (2024, 2025, 2023, 2022):
        f = TEXT_DIR / f"FY{fy}" / f"{code}.txt"
        if f.exists():
            t = f.read_text(encoding="utf-8", errors="replace")
            t = re.sub(r"[ \t]+", " ", t)
            i = -1
            for kw in ("營業比重", "主要產品", "業務範圍", "主要內容"):
                i = t.find(kw)
                if i >= 0:
                    break
            start = max(0, i - 800) if i >= 0 else 0
            return f"FY{fy}", t[start:start + limit]
    return "", ""


def sector_lists():
    """163-sector (110) list with scope text from the official classification PDF, and the 52-sector
    (95) list from the 95 domestic table header."""
    import fitz  # PyMuPDF
    import pandas as pd
    doc = fitz.open(RAW / "io_table" / "docs" / "sectors110.pdf")
    scope = "\n".join(doc[i].get_text() for i in range(39, 88))  # 貳、一、產業部門分類 (pp.33-80)
    (PACK.parent / "sectors_110_scope.txt").write_text(scope, encoding="utf-8")
    df = pd.read_excel(RAW / "io_table" / "basic" / "b095_52_dom.xls", header=None)
    rows = [f"{str(a).strip()}_{str(b).strip()}" for a, b in zip(df[0], df[1])
            if re.fullmatch(r"\d{2}", str(a).strip())]
    (PACK.parent / "sectors_095_52.txt").write_text("\n".join(rows), encoding="utf-8")
    return rows


def main():
    PACK.mkdir(parents=True, exist_ok=True)
    sector_lists()
    rows = []
    for r in target_companies():
        code = r["node_id"]
        env = profile(code)
        fy, ex = excerpt(code)
        rows.append({"node_id": code, "name": r["name"], "graph_tier": r["graph_tier"],
                     "layer": r["layer"], "full_name": val(env, "companyName") if env else "",
                     "industry": val(env, "industryCategory") if env else "",
                     "listing_date_roc": (val(env, "listingDate") or val(env, "OTCDate")) if env else "",
                     "main_business": val(env, "mainBusiness") if env else "",
                     "text_fy": fy})
        body = (f"代號 {code} {r['name']}（{rows[-1]['full_name']}）\n產業類別：{rows[-1]['industry']}\n"
                f"MOPS 主要經營業務：{rows[-1]['main_business']}\n\n年報業務內容摘錄（{fy or '無'}，"
                f"text_peer 抽取）：\n{ex}\n")
        (PACK / f"{code}.txt").write_text(body, encoding="utf-8")
    write_csv(PACK / "companies.csv", rows, list(rows[0].keys()))
    log(f"pack: {len(rows)} companies -> {PACK}")


if __name__ == "__main__":
    main()
