"""
TZZ/系統建置 的 bh 腳本共用 (各腳本開頭 exec 載入; browser-harness 的 helper 已在 globals)。
10/25 實測: 後台頁先載入在 fundaiagent 主機, 之後 SPA 才可能經 esun-ai-challenge.tw/sso 轉一圈換 session;
轉址途中打相對路徑 /api 會拿到主站的 404 (8 次中 5 次)。所以: 等頁面「連續 3 秒」停在後台主機才動作, API 非 200 就重等再試。
"""
import json, time

HOST = "fundaiagent.esun-ai-challenge.tw"


def settle(timeout=40, stable=3):
    """頁面連續 stable 秒都在後台主機 → True; 被導到主站登入頁 (登入過期, 10/25 實測約 45 小時) → "login"; 逾時 → False"""
    n = 0
    for _ in range(timeout):
        h, p = json.loads(js("JSON.stringify([location.host, location.pathname])"))
        if h != HOST and p.startswith("/login"): return "login"
        n = n + 1 if h == HOST else 0
        if n >= stable: return True
        time.sleep(1)
    return False


def login():
    """停在主站登入頁時, 用 run_daily.ps1 從 DPAPI 檔解出、放進環境變數的帳密登入 (使用者 10/25 授權)。帳密不印出、不進 RESULT。成功回 True"""
    import os
    email, pw = os.environ.get("ESUN_LOGIN_EMAIL"), os.environ.get("ESUN_LOGIN_PASS")
    if not (email and pw): return False
    for _ in range(15):                                  # 等表單掛上
        if js("!!document.querySelector('input[type=password]')"): break
        time.sleep(1)
    try: ok = js("""(() => { const em = %s, pw = %s;
        const set = (el, v) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v); el.dispatchEvent(new Event('input', {bubbles: true})); };
        const p = document.querySelector('input[type=password]');
        const e = document.querySelector('input[type=email]') || [...document.querySelectorAll('input')].find(x => x !== p && x.type !== 'hidden');
        if (!p || !e) return false;
        set(e, em); set(p, pw);
        const b = (p.form && p.form.querySelector('button[type=submit]')) || [...document.querySelectorAll('button')].find(x => x.textContent.trim() === '登入' && !x.closest('header, nav'));
        if (!b) return false; b.click(); return true; })()""" % (json.dumps(email), json.dumps(pw)))
    except Exception:                                    # 例外訊息可能帶著含密碼的程式碼: 不往外丟
        ok = False
    if not ok: return False
    for _ in range(30):                                  # 登入後經 /sso 回到後台, 或留在主站已登入
        h, p = json.loads(js("JSON.stringify([location.host, location.pathname])"))
        if h == HOST or not p.startswith("/login"): return True
        time.sleep(1)
    return False


def open_backend(path="/docs"):
    new_tab(f"https://{HOST}{path}"); wait_for_load()
    s = settle()
    if s == "login" and login():                        # 登入過期 → 自動登入後重新打開後台
        new_tab(f"https://{HOST}{path}"); wait_for_load(); s = settle()
    return s


def api(path, tries=4):
    """GET 後台 API → dict(http, url, text); 非 200 (轉址中打到主站) 就等頁面穩定再試。401/403 = 真的沒登入, 不重試"""
    r = None
    for _ in range(tries):
        if settle() == "login": return dict(http=401, url=js("location.href"), text="停在主站登入頁: 登入過期")
        r = json.loads(js(f"""(async () => {{ const r = await fetch('{path}', {{credentials: 'include', headers: {{Accept: 'application/json'}}}});
            return JSON.stringify({{http: r.status, url: location.href, text: await r.text()}}); }})()"""))
        if r["http"] in (200, 401, 403): return r
        time.sleep(3)
    return r
