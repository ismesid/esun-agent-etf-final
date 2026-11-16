"""
自動上傳 D-Plan 到玉山 AI 競技場 (事件層上線計畫步驟 13)。由 run_daily.ps1 -Upload / -Submit 經 ~/.claude/scripts/bh 執行;
不要直接跑 browser-harness (會搶使用者正在用的 Chrome)。browser-harness 的 helper (new_tab, js, upload_file...) 已預先匯入。
環境變數: DPLAN_PATH (要上傳的檔), DPLAN_MODE = check (只上傳看檢核, 不按送出) | submit, DPLAN_SHOTS (截圖資料夾)
最後印一行 RESULT {json}; 任何一步不符預期 (沒登入、時窗不對、檢核不是全數通過、找不到按鈕) 都不按送出。
平台行為 (10/24 實測): 選檔即呼叫檢核; 「送出繳交」按下去沒有確認框; 送出後 /api/submissions/today/ 的 dplan.status = received。
"""
import datetime as dt, json, os, time

exec(open("D:/esun-agent-fund/tools/bh_common.py", encoding="utf-8").read())       # settle / open_backend / api (SSO 轉址競態)
PATH, MODE, SHOTS = os.environ["DPLAN_PATH"], os.environ.get("DPLAN_MODE", "check"), os.environ["DPLAN_SHOTS"]
STAMP = dt.datetime.now().strftime("%H%M%S")
os.makedirs(SHOTS, exist_ok=True)


def result(**kw):
    print("RESULT " + json.dumps(dict(kw, mode=MODE, file=os.path.basename(PATH))))     # 純 ASCII: PowerShell 5.1 以主控台字碼頁解讀原生輸出
    raise SystemExit(0)


def shot(name):
    p = os.path.join(SHOTS, f"{STAMP}_{MODE}_{name}.png"); capture_screenshot(p); return p


def today():
    r = api("/api/submissions/today/")
    return r["http"], (json.loads(r["text"]) if r["http"] == 200 else None)


def panel():
    return json.loads(js("""(() => JSON.stringify({
        rows: [...document.querySelectorAll('.crow')].map(x => x.textContent.trim()),
        notices: [...document.querySelectorAll('.notice-body, strong')].map(x => x.textContent.trim()),
        tags: [...document.querySelectorAll('.tag')].map(x => x.textContent.trim()),
        busy: document.body.innerText.includes('檢核中…'),
        buttons: [...document.querySelectorAll('button')].filter(b => /送出|試繳期間|請修正/.test(b.textContent)).map(b => ({t: b.textContent.trim(), d: b.disabled}))}))()"""))


doc = json.load(open(PATH, encoding="utf-8")); td = doc["trade_date"]
open_backend("/docs")
http, s = today()
if http != 200: result(ok=False, stage="login", detail=f"/api/submissions/today/ HTTP {http} (登入過期? 執行 bh --login 重新登入)", shot=shot("login"))
w, reh, dp = s["window"], s["rehearsal"], s["dplan"]
formal = bool(w.get("is_open")) and w.get("trading_day") == td
rehearsal = reh.get("state") == "open" and reh.get("trading_day") == td
if MODE == "submit" and not formal:
    result(ok=False, stage="window", detail=f"不在 {td} 的正式繳交時窗 (window={w}, rehearsal={reh.get('state')})", shot=shot("window"))
if MODE == "check" and not (formal or rehearsal):
    result(ok=False, stage="window", detail=f"沒有 {td} 的繳交或試繳時窗 (window={w}, rehearsal={reh.get('state')})", shot=shot("window"))
if (dp.get("attempts_remaining") or 0) <= 0: result(ok=False, stage="attempts", detail=f"今日次數已用盡: {dp}")
used0 = dp.get("attempts_used") or 0

if not (settle() is True and js("""!!document.querySelector('input[type=file][accept*="json"]')""")):
    result(ok=False, stage="page", detail="頁面沒有停在後台的文件繳交頁, 或找不到 D-Plan 檔案欄位 (轉址中或改版)", shot=shot("page"))
upload_file('input[type=file][accept*="json"]', PATH)
p = None
for _ in range(60):
    time.sleep(1); p = panel()
    if p["rows"] and not p["busy"]: break
bad = [r for r in p["rows"] if r[:1] in ("✕", "⚠")]
passed = any("收件層檢核全數通過" in r for r in p["rows"]) and not bad and not any("未通過" in n for n in p["notices"])
if not passed:
    result(ok=False, stage="validate", detail="平台檢核不是全數通過 → 不送出", rows=p["rows"], notices=p["notices"][:6], tags=p["tags"], shot=shot("validate"))
if MODE == "check":
    result(ok=True, stage="checked", rehearsal=not formal, tags=p["tags"], rows=p["rows"], shot=shot("checked"))

btn = [b for b in p["buttons"] if b["t"] == "送出繳交" and not b["d"]]
if len(btn) != 1: result(ok=False, stage="button", detail=f"找不到可按的「送出繳交」: {p['buttons']}", shot=shot("button"))
shot("before_submit")
clicked = js("""(() => { const b = [...document.querySelectorAll('button')].filter(x => x.textContent.trim() === '送出繳交' && !x.disabled);
    if (b.length !== 1) return false; b[0].click(); return true; })()""")
if not clicked: result(ok=False, stage="button", detail="按鈕在按下前消失", shot=shot("button"))
for _ in range(60):
    time.sleep(1); http, s = today()
    if http == 200 and s["dplan"].get("status") == "received" and (s["dplan"].get("attempts_used") or 0) > used0: break
else:
    result(ok=False, stage="confirm", clicked=True, detail=f"已按送出但 60 秒內沒確認收件 (HTTP {http}, dplan={s and s.get('dplan')})", shot=shot("confirm"))
d = s["dplan"]
result(ok=True, stage="submitted", submission_id=d.get("submission_id"), submitted_at=d.get("submitted_at"), attempts_used=d.get("attempts_used"),
       tags=panel()["tags"], shot=shot("submitted"))
