"""抓證交所「信用交易統計」（融資融券餘額，全市場彙總），逐日存原始 JSON。

來源：https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date=YYYYMMDD&selectType=MS&response=json
日期：data/tej/panel.pkl 的交易日（2018-01-02～2026-10-14）。
輸出：data/derived/final_report/margin_raw/YYYYMMDD.json（已存在就跳過，可中斷重跑）。
時間對齊（使用時注意）：證交所當日晚間才公布，且以隔日報表的「前日餘額」為最終數字
→ 第 t 日的餘額只能用在 t+1 日以後的決策。
用法（repo 根目錄）：python -u analysis/final_report/data_fetch/fetch_margin.py
"""
import json, os, random, sys, time, urllib.request
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OUT = os.path.join(ROOT, "data", "derived", "final_report", "margin_raw")
os.makedirs(OUT, exist_ok=True)
URL = "https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={}&selectType=MS&response=json"

dates = pd.read_pickle(os.path.join(ROOT, "data", "tej", "panel.pkl"))["close"].index
def valid(d):
    """已存且內容有效（stat OK、日期相符、有融資金額列）才跳過；否則重抓。"""
    f = os.path.join(OUT, d + ".json")
    if not os.path.exists(f):
        return False
    try:
        js = json.load(open(f, encoding="utf-8"))
        return js.get("stat") == "OK" and js.get("date") == d and any(
            r[0].startswith("融資金額") for t in js.get("tables", []) for r in t.get("data", []))
    except Exception:
        return False


todo = [d.strftime("%Y%m%d") for d in dates if not valid(d.strftime("%Y%m%d"))]
print(f"交易日 {len(dates)}，待抓 {len(todo)}", flush=True)

fail = 0
for i, d in enumerate(todo, 1):
    for attempt in range(4):
        try:
            req = urllib.request.Request(URL.format(d), headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
            js = json.loads(raw)
            if js.get("stat") != "OK":
                print(f"{d} stat={js.get('stat')}", flush=True)
            with open(os.path.join(OUT, d + ".json"), "w", encoding="utf-8") as f:
                f.write(raw)
            break
        except Exception as e:
            wait = 30 * (attempt + 1)
            print(f"{d} 失敗（{e}），{wait} 秒後重試", flush=True)
            time.sleep(wait)
    else:
        fail += 1
    if i % 50 == 0:
        print(f"{i}/{len(todo)} 完成（{d}），失敗 {fail}", flush=True)
    time.sleep(3 + random.random() * 2)
print(f"全部完成，失敗 {fail}", flush=True)
