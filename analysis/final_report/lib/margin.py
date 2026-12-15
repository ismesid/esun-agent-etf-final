"""融資金額序列（PLAN_v2 §3）。Bal_k＝k 日最終融資金額＝k 之後下一份報表的「前日餘額」（仟元）。
回傳 Series，index＝k（經濟所屬日）；另回傳驗證摘要。d 日晚上可得 Bal_{d−1}（d 日報表的前日餘額）。"""
import os, json
import pandas as pd
import bridge as B

RAW = os.path.join(B.OUT, "margin_raw")


def _num(s):
    return float(str(s).replace(",", ""))


def load_margin(dates):
    rows, bad = [], []
    for d in dates:
        f = os.path.join(RAW, d.strftime("%Y%m%d") + ".json")
        if not os.path.exists(f):
            bad.append((d, "missing")); continue
        js = json.load(open(f, encoding="utf-8"))
        if js.get("stat") != "OK" or js.get("date") != d.strftime("%Y%m%d"):
            bad.append((d, f"stat={js.get('stat')} date={js.get('date')}")); continue
        tab = [t for t in js.get("tables", []) if "信用交易統計" in t.get("title", "")]
        row = [r for r in (tab[0]["data"] if tab else []) if r[0].startswith("融資金額")]
        if not row or tab[0]["fields"][4] != "前日餘額":
            bad.append((d, "no row/field")); continue
        rows.append((d, _num(row[0][4]), _num(row[0][5])))
    R = pd.DataFrame(rows, columns=["report_date", "prev_bal", "today_bal"]).set_index("report_date")
    # 報表 d 的前日餘額 → 屬於前一個交易日
    idx = list(dates)
    pos = {d: i for i, d in enumerate(idx)}
    bal = pd.Series({idx[pos[d] - 1]: v for d, v in R.prev_bal.items() if pos[d] > 0}).sort_index()
    return bal, pd.DataFrame(bad, columns=["date", "problem"])


def margin_change20(dates):
    """M_d = log(Bal_{d−1}/Bal_{d−21})，index＝d。"""
    import numpy as np
    bal, bad = load_margin(dates)
    b = bal.reindex(dates)
    lagged = b.shift(1)                       # 在 d 列放 Bal_{d−1}
    return np.log(lagged / lagged.shift(20)), bad
