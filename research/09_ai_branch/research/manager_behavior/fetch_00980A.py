# bh 腳本：野村投信官網 PCF 逐日抓 00980A 持股（公開資料、唯讀；間隔 1.5 秒；可續跑）
import datetime as dt, json, os, time
OUT = r"D:\esun-agent-fund\ai_branch\research\manager_behavior\raw\00980A"
os.makedirs(OUT, exist_ok=True)
new_tab("https://www.nomurafunds.com.tw/ETFWEB/pcf"); wait_for_load(); time.sleep(4)
d, end, n_ok = dt.date(2025, 5, 6), dt.date(2026, 11, 9), 0
while d <= end:
    p = os.path.join(OUT, f"{d}.json")
    if d.weekday() < 5 and not os.path.exists(p):
        for k in range(3):
            try:
                r = json.loads(js("""(async()=>{const r=await fetch('/API/ETFAPI/api/Fund/GetFundTradeInfo',{method:'POST',headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({Type:1,Keyword:'',FundNo:'00980A',Date:'%s'})});return JSON.stringify({s:r.status,t:await r.text()});})()""" % d.strftime("%Y/%m/%d")))
                if r["s"] == 200:
                    with open(p + ".tmp", "w", encoding="utf-8") as f:
                        f.write(r["t"])
                    os.replace(p + ".tmp", p); n_ok += 1
                    break
            except Exception as e:  # noqa: BLE001
                print("ERR", d, str(e)[:120])
            time.sleep(5)
        time.sleep(1.5)
    d += dt.timedelta(days=1)
print("RESULT", json.dumps({"fetched": n_ok}))
