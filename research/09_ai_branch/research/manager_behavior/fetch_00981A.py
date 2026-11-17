# bh 腳本（PYTHONUTF8=1 ~/.claude/scripts/bh < 本檔）：統一投信官網 PCF（申購買回清單）逐日抓 00981A 持股，存原始 JSON。
# 公開資料、唯讀；每次間隔 1.5 秒；已抓過的日子跳過（可續跑）。查詢日 D 的清單 = D 前一個交易日收盤後的持股（TranDate）。
import datetime as dt, json, os, time
OUT = r"D:\esun-agent-fund\ai_branch\research\manager_behavior\raw\00981A"
os.makedirs(OUT, exist_ok=True)
new_tab("https://www.ezmoney.com.tw/ETF/Transaction/PCF"); wait_for_load(); time.sleep(3)
d, end, n_ok, n_skip = dt.date(2025, 5, 28), dt.date(2026, 11, 9), 0, 0
while d <= end:
    if d.weekday() < 5:
        p = os.path.join(OUT, f"{d}.json")
        if not os.path.exists(p):
            roc = f"{d.year - 1911}/{d.month:02d}/{d.day:02d}"
            for k in range(3):
                try:
                    r = json.loads(js("""(async()=>{const r=await fetch('/ETF/Transaction/GetPCF',{method:'POST',headers:{'Content-Type':'application/json; charset=utf-8'},
                        body:JSON.stringify({fundCode:'49YTW',date:'%s',specificDate:true})});return JSON.stringify({s:r.status,t:await r.text()});})()""" % roc))
                    if r["s"] == 200:
                        with open(p + ".tmp", "w", encoding="utf-8") as f:
                            f.write(r["t"])
                        os.replace(p + ".tmp", p); n_ok += 1
                        break
                except Exception as e:  # noqa: BLE001
                    print("ERR", d, str(e)[:120])
                time.sleep(5)
            time.sleep(1.5)
        else:
            n_skip += 1
    d += dt.timedelta(days=1)
print("RESULT", json.dumps({"fetched": n_ok, "skipped": n_skip}))
