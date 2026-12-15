"""補抓後 9 天官方公開資料（PLAN_live_cf 修訂二 #4）。python live_cf_fetch.py
- 同一支抓取程式的端點與參數（比賽版 feeds.URLS；UA 改通用字串）；12 個每日來源（不含月營收：LATEST_ONLY，固定用 11/16 已知）。
- 日期：重疊 5 天 11/10、11/11、11/12、11/13、11/16（格式比對用）＋ 11/17～11/27 工作日（延伸用）；另抓證交所 115 年休市表。
- 原始回應先存檔再解析（不在這裡解析、不拒收），存在 data/derived/final_report/live_cf/raw_refetch/<source>/<key>.raw＋.meta.json；
  不覆寫第一次交付的存檔；已抓過的檔不重抓（可續跑）。每次請求間隔 3～5 秒。
"""
import datetime as dt, hashlib, json, os, random, sys, time
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import livewire as L
import paths as PT
import requests

F = L.F
SOURCES = ["twse_quotes", "tpex_quotes", "twse_bwibbu", "tpex_pe", "twse_qfiis", "tpex_qfii", "twse_exright", "tpex_exright",
           "twse_notice", "twse_disposal", "tpex_notice", "tpex_disposal"]
OVERLAP = ["2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-16"]
EXT = [str(d.date()) for d in pd.bdate_range("2026-11-17", "2026-11-27")]
HOLIDAY_URLS = ["https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?date=20260101&response=json"]   # queryYear 參數會被忽略（回 116 年），改用 date
assert os.path.abspath(PT.REFETCH) != os.path.abspath(PT.RAW)
s = requests.Session()
UA = {"User-Agent": "Mozilla/5.0"}                                  # 通用 UA（不送比賽版 UA 中的專案名稱；不影響回應內容）


def save(source, key, url):
    d = os.path.join(PT.REFETCH, source); os.makedirs(d, exist_ok=True)
    p, pm = os.path.join(d, f"{key}.raw"), os.path.join(d, f"{key}.meta.json")
    if os.path.exists(p) and os.path.exists(pm):
        return "skip"
    err = None
    for attempt in range(3):
        try:
            r = s.get(url, headers=UA, timeout=30)
            if r.status_code == 200 and len(r.content) > 50:
                break
            err = f"HTTP {r.status_code} len {len(r.content)}"
        except Exception as e:  # noqa: BLE001
            err = repr(e)
        time.sleep(5 * (attempt + 1))
    else:
        print("FAIL", source, key, err, flush=True); return "fail"
    b = r.content
    open(p, "wb").write(b)
    json.dump(dict(source=source, key=key, url=url, final_url=r.url, authority=F.AUTHORITY.get(source, "twse"),
                   fetched_at=F.now_tw().isoformat(), sha256=hashlib.sha256(b).hexdigest(), bytes=len(b), refetch=True),
              open(pm, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    time.sleep(random.uniform(3, 5))
    return "ok"


for u in HOLIDAY_URLS:
    if save("twse_holiday", "115", u) in ("ok", "skip"):
        break
# 完整性核對用（不當輸入）：證交所除權息計算結果表 TWT49U（事後紀錄，可查歷史），11/17～11/27
# （舊端點 exchangeReport/TWT49U 回錯誤訊息，存成同目錄無 _rwd 的檔，不使用）
save("twse_exright_results", "2026-11-17_2026-11-27_rwd",
     "https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20261117&endDate=20261127&response=json")
n = 0
for key in OVERLAP + EXT:
    for src in SOURCES:
        st = save(src, key, F.URLS[src](key)); n += st == "ok"
        print(key, src, st, flush=True)
print("done, new requests:", n)
