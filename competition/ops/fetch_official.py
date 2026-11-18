"""
唯讀抓平台官方數據 (淨值走勢、帳戶、持股、成交摘要、排行榜), 存 D:\\esun-agent-fund\\official\\latest.json 與當天日期一份。
由 publish_dashboard.ps1 經 ~/.claude/scripts/bh 執行 (帳密由它從 DPAPI 檔放進環境變數, 登入過期時自動登入)。
API 欄位格式 10/26 時還是 not_scored 的空殼; 有資料後的實際欄位 10/27 晚才能實測。最後一行印 RESULT {json} (純 ASCII)。
"""
import datetime as dt, json, os, time

exec(open("D:/esun-agent-fund/tools/bh_common.py", encoding="utf-8").read())
OUT = r"D:\esun-agent-fund\official"
os.makedirs(OUT, exist_ok=True)
if open_backend("/overview") is not True:
    print("RESULT " + json.dumps(dict(ok=False, stage="login"))); raise SystemExit(0)

snap, bad = {"fetched_at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}, []
for key, path in (("dashboard", "/api/dashboard/"), ("portfolio", "/api/portfolio/"), ("trades", "/api/portfolio/trades/?page=1"), ("ranking", "/api/ranking/")):
    r = api(path)
    if r["http"] == 200: snap[key] = json.loads(r["text"])
    else: bad.append(f"{key}:{r['http']}")
rows, page = [], 1                                    # 持股可能分頁
while page <= 10:
    r = api(f"/api/portfolio/holdings/?page={page}")
    if r["http"] != 200: bad.append(f"holdings:{r['http']}"); break
    j = json.loads(r["text"]); rows += j.get("results") or []
    if not j.get("next"): snap["holdings"] = dict(j, results=rows); break
    page += 1
# 排行榜全部頁數 (期末同儕分析用, Linda 11/18 請求)。原本的 ranking (第 1 頁) 不動, 儀表板照舊只用它;
# 這段失敗只記在 ranking_all_err, 不算進 bad, 免得儀表板誤報「官方數據沒抓到」
rk, page, first, err_all = [], 1, None, []
while page <= 20:
    r = api(f"/api/ranking/?page={page}")
    if r["http"] != 200: err_all.append(f"ranking_all:{r['http']}@p{page}"); break
    j = json.loads(r["text"]); first = first or j; rk += j.get("results") or []
    if not j.get("next"): snap["ranking_all"] = dict(first, results=rk, next=None); break
    page += 1
    time.sleep(0.5)
else:
    err_all.append("ranking_all:over_20_pages")
if err_all: snap["ranking_all_err"] = err_all
with open(os.path.join(OUT, "latest.json"), "w", encoding="utf-8") as f: json.dump(snap, f, ensure_ascii=False, indent=1)
day = (snap.get("portfolio") or {}).get("date") or dt.date.today().isoformat()
with open(os.path.join(OUT, f"{day}.json"), "w", encoding="utf-8") as f: json.dump(snap, f, ensure_ascii=False, indent=1)
ra = snap.get("ranking_all") or {}
print("RESULT " + json.dumps(dict(ok=not bad, bad=bad, state=(snap.get("portfolio") or {}).get("state"), date=day, holdings=len(rows),
                                  ranking_all=f"{len(ra.get('results') or [])}/{ra.get('count')}", ranking_all_err=err_all)))
