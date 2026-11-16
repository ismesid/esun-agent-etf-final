"""
主動 ETF 持股快照 (每日 AS 監控用) → data_live/etf/<抓取日>/snapshot.csv 或 outputs/p4/etf_holdings_snapshot.csv (10/18 抓取, 資料日 10/16)。
與 scripts/p4_etf_snapshot.py 相同解析規則。latest_snapshot(asof) 取「抓取日 ≤ asof」的最新一份。
2026-10-20 起不再抓 MoneyDJ (D4-2: 其條款禁止 AI 用途); parse_page 只解析已保存的原始頁。替代來源 (各投信官網) 接上前,
AS 沿用最後一份快照, 有效期限見 live/daily.py 的 AS_SNAPSHOT_MAX_AGE_DAYS。
"""
from __future__ import annotations
import glob, hashlib, os, re
import pandas as pd

RV = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ETF_DIR = os.path.join(RV, "data_live", "etf")
ROW = re.compile(r"etfid=([^&']+)&back=[^']*'>([^<]*)</a></td><td class=\"col06\">([-\d.,]*)</td>")


def parse_page(b, etf, fetched_at=None, url=None):
    s = b.decode("big5", errors="replace")
    m = re.search(r"資料日期：(\d{4}/\d{2}/\d{2})", b.decode("utf-8", errors="replace"))
    asof = m.group(1).replace("/", "-") if m else None
    i = s.find("stable3"); tb = s[i:s.find("</table>", i)]
    rows = []
    for k, (c, n, w) in enumerate(ROW.findall(tb), 1):
        code = c.split(".")[0]
        rows.append(dict(etf=etf, rank=k, code=code, raw_id=c, weight=float(w.replace(",", "")) / 100 if w else float("nan"),
                         is_tw_stock=bool((c.endswith(".TW") or c.endswith(".TWO")) and code.isdigit() and len(code) == 4),
                         is_stock=not c.endswith(".TF"), content_as_of=asof, fetched_at=fetched_at, source_url=url,
                         raw_sha256=hashlib.sha256(b).hexdigest()))
    return rows


def latest_snapshot(asof):
    """回傳 (DataFrame, path)；只取抓取日 ≤ asof 的快照; 都沒有 → p4 的 10/18 快照 (若抓取日 ≤ asof)"""
    cands = sorted(p for p in glob.glob(os.path.join(ETF_DIR, "*", "snapshot.csv")) if os.path.basename(os.path.dirname(p)) <= str(asof))
    p4 = os.path.join(RV, "outputs", "p4", "etf_holdings_snapshot.csv")
    if not cands and os.path.exists(p4) and "2026-10-18" <= str(asof):
        cands = [p4]
    if not cands: return None, None
    return pd.read_csv(cands[-1], dtype={"code": str, "etf": str}), cands[-1]
