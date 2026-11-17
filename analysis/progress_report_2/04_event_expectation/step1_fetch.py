"""04 步驟 1：重抓事件原始檔（開發集與測試集同一套，2026-08-01～11-16）。

每個請求的回應原樣存到 data/derived/progress_report_2/04/raw/<來源>/<鍵>.json；已存在就跳過（可中斷接續）。
不呼叫任何 AI。用法：python step1_fetch.py [mops|detail|notice|cnyes|priority|all]
priority：依 units.parquet 的開發集抽樣（試呼叫 1 筆＋40 筆），把它們 30 天記憶要用的重訊內文鍵寫到 detail_priority.txt；
detail 會先抓這些，再抓其餘（11/17 C 方案：開發集先行、其餘背景照原速度）。
"""
import json
import random
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[3]
PACK = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117"
OUT = ROOT / "data/derived/progress_report_2/04/raw"
CODES = set(open(PACK / "repo_資料探勘/TZZ/隊友給的資料/tej_export/stock_codes_150.txt", encoding="utf-8").read().split())
START, END = "2026-08-01", "2026-11-16"
TW = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
MOPS = "https://mops.twse.com.tw/mops/api/"
MOPS_H = {**UA, "Content-Type": "application/json", "Referer": "https://mops.twse.com.tw/mops/"}
S = requests.Session()


def save(src, key, fetch, sleep=1.5):
    p = OUT / src / f"{key}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    for k in range(5):
        try:
            data = fetch()
            break
        except Exception as e:
            print(f"  {src} {key} 失敗 {type(e).__name__}: {str(e)[:80]}，{30 * (k + 1)} 秒後重試", flush=True)
            time.sleep(30 * (k + 1))
    else:
        print(f"  {src} {key} 放棄", flush=True)
        return None
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"_fetched_at": datetime.now(TW).isoformat(timespec="seconds"), "data": data},
                            ensure_ascii=False), encoding="utf-8")
    time.sleep(sleep + random.random())
    return {"data": data}


def post_mops(api, body):
    r = S.post(MOPS + api, data=json.dumps(body), headers=MOPS_H, timeout=60)
    r.raise_for_status()
    j = r.json()
    if str(j.get("code")) != "200" and "查無" not in str(j.get("message", "")):
        raise ValueError(f"{api} {j.get('code')} {j.get('message')}")
    return j


def days():
    return pd.date_range(START, END).strftime("%Y-%m-%d").tolist()


def mops():
    """重大訊息清單：全市場一天一次。"""
    for d in days():
        y, m, dd = d.split("-")
        j = save("mops_list", d, lambda: post_mops("t05st02", {"year": str(int(y) - 1911), "month": str(int(m)), "day": str(int(dd))}), 3)
        n = len(((j or {}).get("data", {}).get("result") or {}).get("data", []) or [])
        print(f"mops {d}: {n}", flush=True)


def detail():
    """150 檔的重大訊息內文。"""
    todo = []
    for f in sorted((OUT / "mops_list").glob("*.json")):
        rows = (json.loads(f.read_text(encoding="utf-8"))["data"].get("result") or {}).get("data", []) or []
        for row in rows:
            if str(row[2]).strip() in CODES and len(row) > 5 and isinstance(row[5], dict):
                todo.append(row[5])
    pf = OUT.parent / "detail_priority.txt"
    pri = set(pf.read_text(encoding="utf-8").split()) if pf.exists() else set()
    kf = lambda q: f"{q['parameters']['companyId']}_{q['parameters']['enterDate']}_{q['parameters']['serialNumber']}"
    todo.sort(key=lambda q: kf(q) not in pri)
    n_pri = sum(kf(q) in pri for q in todo)
    print(f"內文 {len(todo)} 則（優先 {n_pri}）", flush=True)
    for i, q in enumerate(todo):
        if i == n_pri and n_pri:
            print(f"  優先 {n_pri} 則完成", flush=True)
        p = q["parameters"]
        key = f"{p['companyId']}_{p['enterDate']}_{p['serialNumber']}"
        save("mops_detail", key, lambda: post_mops(q.get("apiName", "t05st02_detail"), p), 3)
        if i % 50 == 0:
            print(f"  {i}/{len(todo)}", flush=True)


def priority():
    """開發集抽樣（與 step4 同一個種子與抽法）30 天記憶內的 150 檔重訊內文鍵。"""
    U = pd.read_parquet(OUT.parent / "units.parquet")
    dev = U[U.set == "dev"]
    pick = pd.concat([dev.sample(1, random_state=20261117), dev.sample(40, random_state=20261117)]).drop_duplicates(["T", "code"])
    rows = []
    for f in sorted((OUT / "mops_list").glob("*.json")):
        for row in (json.loads(f.read_text(encoding="utf-8"))["data"].get("result") or {}).get("data", []) or []:
            code = str(row[2]).strip()
            if code in CODES and len(row) > 5 and isinstance(row[5], dict):
                d = re.sub(r"\D", "", str(row[0]))
                ts = f"{int(d[:-4]) + 1911:04d}-{d[-4:-2]}-{d[-2:]}T{row[1]}+08:00"
                p = row[5]["parameters"]
                rows.append((code, ts, f"{p['companyId']}_{p['enterDate']}_{p['serialNumber']}"))
    keys = set()
    t0 = U.loc[U.set == "test", "T"].min()  # 測試集全部單位的記憶窗口（第一個測試日 08:30 往前 30 天起）
    lo_test = (datetime.fromisoformat(f"{t0}T08:30:00+08:00") - timedelta(days=30)).isoformat()
    keys |= {k for c, ts, k in rows if ts >= lo_test}
    for r in pick.itertuples():
        cut = datetime.fromisoformat(f"{r.T}T08:30:00+08:00")
        lo = (cut - timedelta(days=30)).isoformat()
        keys |= {k for c, ts, k in rows if c == r.code and lo <= ts <= cut.isoformat()}
    (OUT.parent / "detail_priority.txt").write_text(chr(10).join(sorted(keys)), encoding="utf-8")
    print(f"開發集抽樣 {len(pick)} 筆＋測試集窗口（{lo_test[:10]} 起）；優先內文 {len(keys)} 則")


def get_json(url):
    r = S.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    return r.json()


def notice():
    """注意股、處置股：每月一次區間查詢。"""
    for a in pd.date_range(START, END, freq="MS"):
        b = min(a + pd.offsets.MonthEnd(0), pd.Timestamp(END))
        k = a.strftime("%Y-%m")
        s1, e1 = a.strftime("%Y%m%d"), b.strftime("%Y%m%d")
        s2, e2 = a.strftime("%Y/%m/%d"), b.strftime("%Y/%m/%d")
        save("twse_notice", k, lambda: get_json(f"https://www.twse.com.tw/announcement/notice?response=json&startDate={s1}&endDate={e1}"), 3)
        save("twse_punish", k, lambda: get_json(f"https://www.twse.com.tw/announcement/punish?response=json&startDate={s1}&endDate={e1}"), 3)
        save("tpex_attention", k, lambda: get_json(f"https://www.tpex.org.tw/www/zh-tw/bulletin/attention?startDate={s2}&endDate={e2}&response=json"), 3)
        save("tpex_disposal", k, lambda: get_json(f"https://www.tpex.org.tw/www/zh-tw/bulletin/disposal?startDate={s2}&endDate={e2}&response=json"), 3)
        print(f"notice {k} ok", flush=True)


def cnyes():
    """鉅亨台股新聞：一天一段（台北 00:00:00～23:59:59），逐頁抓到空頁為止（API 的 total 不可靠，11/17 實測）。"""
    for d in days():
        t0 = int(datetime.fromisoformat(d).replace(tzinfo=TW).timestamp())
        page = 1
        while page <= 40:
            u = f"https://api.cnyes.com/media/api/v1/newslist/category/tw_stock?startAt={t0}&endAt={t0 + 86399}&limit=30&page={page}"
            j = save("cnyes", f"{d}_p{page:02d}", lambda: get_json(u), 1)
            if not (j or {}).get("data", {}).get("items", {}).get("data"):
                break
            page += 1
        print(f"cnyes {d}: {page - 1} 頁", flush=True)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what == "priority":
        priority()
    for name, fn in [("notice", notice), ("cnyes", cnyes), ("mops", mops), ("detail", detail)]:
        if what in (name, "all"):
            fn()
