"""Phase 6: 抓取官方日資料到快取 (data_live/raw), 供 TEJ 對照與回放。用法: python p6_fetch_history.py START END"""
import os, sys, json, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.live import feeds as F
cal = json.load(open(os.path.join(RV, "..", "audit_inlcude_bloombreg_2ndo", "evidence", "twse_holidaySchedule_115.json"), encoding="utf-8"))
hol = {r[0] for r in cal["data"] if "開始交易" not in r[1] and "最後交易" not in r[1]}
a, b = sys.argv[1], sys.argv[2]
days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(a, b) if d.strftime("%Y-%m-%d") not in hol]
log = []
for d in days:
    for s in ("twse_quotes", "tpex_quotes", "twse_bwibbu", "tpex_pe", "twse_qfiis", "tpex_qfii", "twse_exright", "tpex_exright"):
        try:
            D, m = F.get(s, d); log.append((d, s, "ok", len(D)))
        except Exception as e:
            log.append((d, s, type(e).__name__, str(e)[:80]))
    print(d, sum(1 for x in log if x[0] == d and x[2] == "ok"), "/8", flush=True)
# 月營收: 官方 OpenAPI 只有最新一期, 不能回溯 (2026-10-20 起不再抓 mopsov); 每晚由 scripts/daily.py fetch 存當日快照
pd.DataFrame(log, columns=["key", "source", "status", "n"]).to_csv(os.path.join(RV, "outputs", "p6", f"fetch_log_{a}_{b}.csv"), index=False)
