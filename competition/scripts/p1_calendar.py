"""
Phase 1 交易/提交日曆: 由 TWSE 115 年開休市 (官方 JSON) 推得 2026-10-21 ~ 2026-11-30 每日的交易日、提交窗口、文件期限。
輸出 outputs/p1_trading_calendar.csv ; 並檢查: 10/26 休市、10/27–11/27 交易日數 = 24 (與辦法一致)
"""
import json, os, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.join(RV, "..", "audit_inlcude_bloombreg_2ndo", "evidence", "twse_holidaySchedule_115.json")
d = json.load(open(H, encoding="utf-8"))
hol = {r[0]: r[1] for r in d["data"] if "開始交易" not in r[1] and "最後交易" not in r[1]}
days = pd.date_range("2026-10-21", "2026-11-30")
rows = []
for x in days:
    s = x.strftime("%Y-%m-%d"); trade = x.weekday() < 5 and s not in hol
    rows.append(dict(date=s, weekday=x.day_name()[:3], twse_trading=trade, holiday_name=hol.get(s, ""),
                     in_prelim_period="2026-10-26" <= s <= "2026-11-27",
                     strategy_doc_window="2026-10-21" <= s <= "2026-10-26"))
C = pd.DataFrame(rows)
tds = C[C.twse_trading & C.in_prelim_period].date.tolist()
C["submission_window"] = ""
for k, t in enumerate(tds):
    prev = (pd.Timestamp(t) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    C.loc[C.date == t, "submission_window"] = f"{prev} 19:30 ~ {t} 08:55 (+08:00)"
C["prelim_trading_day_no"] = C.date.map({t: k + 1 for k, t in enumerate(tds)})
C.to_csv(os.path.join(RV, "outputs", "p1_trading_calendar.csv"), index=False, encoding="utf-8-sig")
assert not C.loc[C.date == "2026-10-26", "twse_trading"].item(), "10/26 should be holiday"
print("10/26 holiday:", hol.get("2026-10-26"))
print("prelim trading days:", len(tds), tds[0], "->", tds[-1])
assert len(tds) == 24
print("CHECK PASS: 24 trading days = REG 四(三)")
