"""
Phase 4: 解析 30 檔主動 ETF 持股頁 (MoneyDJ 第三方彙整, 非投信官方揭露; 原始 HTML 與抓取紀錄在 evidence/etf_snapshots_20261018/raw)
輸出 outputs/p4/etf_holdings_snapshot.csv: etf, rank, code, name, weight (占基金淨值, 分數), is_tw_stock, content_as_of, fetched_at, source_url, raw_sha256
檢查: 30 檔齊全、與官方清單一致、權重加總、日期
"""
import os, re, csv, hashlib, json, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); ROOT = os.path.abspath(os.path.join(RV, "..", ".."))
RAW = os.path.join(RV, "evidence", "etf_snapshots_20261018", "raw"); OUT = os.path.join(RV, "outputs", "p4"); os.makedirs(OUT, exist_ok=True)
official = pd.read_csv(os.path.join(ROOT, "esun-agent-fund", "config", "active_etfs.csv"), dtype=str)
log = {l.split()[0]: l.split() for l in open(os.path.join(RAW, "fetch_log.txt"), encoding="utf-8") if l.strip()}
ROW = re.compile(r"etfid=([^&']+)&back=[^']*'>([^<]*)</a></td><td class=\"col06\">([-\d.,]*)</td>")
rows, chk = [], []
for t in official.ticker:
    p = os.path.join(RAW, f"{t}.html"); b = open(p, "rb").read(); s = b.decode("big5", errors="replace")
    m = re.search(r"資料日期：(\d{4}/\d{2}/\d{2})", b.decode("utf-8", errors="replace")) or re.search(r"(\d{4}/\d{2}/\d{2})", s[s.find("stable3") - 3000:s.find("stable3")])
    asof = m.group(1).replace("/", "-") if m else None
    i = s.find("stable3"); j = s.find("</table>", i); tb = s[i:j]
    items = [(c, n, float(w.replace(",", "")) / 100 if w else float("nan")) for c, n, w in ROW.findall(tb)]
    for k, (c, n, w) in enumerate(items, 1):
        code = c.split(".")[0]; tw = c.endswith(".TW") or c.endswith(".TWO")
        rows.append(dict(etf=t, rank=k, code=code, raw_id=c, name=re.sub(r"\(.*\)$", "", n), weight=w, is_tw_stock=bool(tw and code.isdigit() and len(code) == 4), is_stock=not c.endswith(".TF"),
                         content_as_of=asof, fetched_at=log[t][1] if t in log else None,
                         source_url=f"https://www.moneydj.com/ETF/X/Basic/Basic0007B.xdjhtm?etfid={t}.TW", raw_sha256=hashlib.sha256(b).hexdigest()))
    tws = [r for r in rows if r["etf"] == t]
    chk.append(dict(etf=t, n_lines=len(items), n_tw_stocks=sum(r["is_tw_stock"] for r in tws), weight_sum=round(sum(r["weight"] for r in tws), 4),
                    top15_stock_weight=round(sum(sorted([r["weight"] for r in tws if r["is_stock"]], reverse=True)[:15]), 4),
                    top15_tw_weight=round(sum(sorted([r["weight"] for r in tws if r["is_stock"]], reverse=True)[:15][:0] or [r["weight"] for r in sorted([r for r in tws if r["is_stock"]], key=lambda r: -r["weight"])[:15] if r["is_tw_stock"]]), 4),
                    content_as_of=asof, foreign_heavy=sum(r["weight"] for r in tws if not r["is_tw_stock"]) > 0.5))
D = pd.DataFrame(rows); D.to_csv(os.path.join(OUT, "etf_holdings_snapshot.csv"), index=False, encoding="utf-8-sig")
K = pd.DataFrame(chk); K.to_csv(os.path.join(OUT, "etf_snapshot_checks.csv"), index=False, encoding="utf-8-sig")
print(K.to_string()); print("ETFs parsed", D.etf.nunique(), "rows", len(D))
assert D.etf.nunique() == 30 and set(D.etf) == set(official.ticker)
