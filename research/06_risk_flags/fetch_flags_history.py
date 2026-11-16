"""回補證交所、櫃買中心公布的「注意有價證券」與「處置有價證券」清單（2018-01 起，按月查詢），供第二階段的風險旗標檢驗。

    python -X utf8 TZZ\\風險旗標檢驗\\fetch_flags_history.py 2018-01 2026-10     # 已抓過的月份會跳過，可中斷後續跑

只收集公告，不碰任何報酬（可以在預登記之前做）。原始回應存 D:\\esun-agent-fund\\flags_history\\raw\\<來源>\\<YYYY-MM>.json（不進 git），
解析後寫 D:\\esun-agent-fund\\flags_history\\events.csv：market, kind (notice 注意 / disposal 處置), code, name, announce_date,
disp_start, disp_end, n_cum, info。每次請求間隔 ≥ 3.5 秒；回應要解析成功才寫入快取（同 remediation_v1 稽核 #4 的做法）。
來源：證交所 /announcement/notice、/announcement/punish；櫃買 /www/zh-tw/bulletin/attention、/bulletin/disposal（皆為官網 JSON）。
條款：兩站的使用條款都限制自動化下載，隊伍先前的決定是低速抓取、自負風險（每日交易系統上線規劃 §8）。
"""
from __future__ import annotations

import calendar
import csv
import json
import re
import sys
import time
from pathlib import Path

import requests

OUT = Path(r"D:\esun-agent-fund\flags_history")
UA = {"User-Agent": "Mozilla/5.0 (research; esun TEAM_11586)"}
SLEEP = 3.5


def _roc(s: str) -> str:
    """'115.10.19'、'115/10/19'、'1151019' → '2026-10-19'；無法解析 → ''"""
    m = re.findall(r"\d+", str(s))
    if len(m) == 1 and len(m[0]) == 7:
        m = [m[0][:3], m[0][3:5], m[0][5:]]
    return f"{int(m[0]) + 1911:04d}-{int(m[1]):02d}-{int(m[2]):02d}" if len(m) >= 3 else ""


def _span(s: str) -> tuple[str, str]:
    """'115/10/20～115/10/27' → ('2026-10-20', '2026-10-27')"""
    d = re.findall(r"\d{2,3}[./]\d{1,2}[./]\d{1,2}", str(s))
    return (_roc(d[0]), _roc(d[1])) if len(d) >= 2 else ("", "")


def _table(j: dict):
    t = (j.get("tables") or [j])[0]
    return t.get("fields") or [], t.get("data") or []


def _col(fields, *names):
    for n in names:
        for k, f in enumerate(fields):
            if n in f:
                return k
    raise KeyError(f"{names} not in {fields}")


def parse(source: str, j: dict) -> list[dict]:
    if str(j.get("stat", "ok")).lower() not in ("ok", "ok.") and not j.get("tables"):
        raise ValueError(f"stat={j.get('stat')}")
    f, rows = _table(j)
    if not rows:
        return []
    market, kind = source.split("_")
    out = []
    c, nm0 = _col(f, "證券代號"), _col(f, "證券名稱")
    nm = lambda r: re.sub(r"\([^)]*\)", "", str(r[nm0])).strip()      # 櫃買處置清單的名稱夾帶網頁連結
    if kind == "notice":
        d, cum, info = _col(f, "日期", "公告日期"), _col(f, "累計"), _col(f, "注意交易資訊")
        for r in rows:
            out.append(dict(market=market, kind="notice", code=str(r[c]).strip(), name=nm(r), announce_date=_roc(r[d]),
                            disp_start="", disp_end="", n_cum=str(r[cum]).strip(), info=re.sub(r"<[^>]+>", "", str(r[info]))[:200]))
    else:
        d, cum, span = _col(f, "公布日期"), _col(f, "累計"), _col(f, "處置起迄時間", "處置起訖時間")
        why = _col(f, "處置條件", "處置原因")
        for r in rows:
            s, e = _span(r[span])
            out.append(dict(market=market, kind="disposal", code=str(r[c]).strip(), name=nm(r), announce_date=_roc(r[d]),
                            disp_start=s, disp_end=e, n_cum=str(r[cum]).strip(), info=re.sub(r"\s+", " ", str(r[why]))[:200]))
    return out


def url(source: str, y: int, m: int) -> str:
    last = calendar.monthrange(y, m)[1]
    a, b = f"{y}{m:02d}01", f"{y}{m:02d}{last}"
    A, B = f"{y}/{m:02d}/01", f"{y}/{m:02d}/{last}"
    return {"twse_notice": f"https://www.twse.com.tw/announcement/notice?response=json&startDate={a}&endDate={b}",
            "twse_disposal": f"https://www.twse.com.tw/announcement/punish?response=json&startDate={a}&endDate={b}",
            "tpex_notice": f"https://www.tpex.org.tw/www/zh-tw/bulletin/attention?startDate={A}&endDate={B}&response=json",
            "tpex_disposal": f"https://www.tpex.org.tw/www/zh-tw/bulletin/disposal?startDate={A}&endDate={B}&response=json"}[source]


def fetch(source: str, y: int, m: int) -> list[dict]:
    p = OUT / "raw" / source / f"{y}-{m:02d}.json"
    if p.exists():
        return parse(source, json.loads(p.read_bytes().decode("utf-8")))
    for attempt in range(3):
        try:
            r = requests.get(url(source, y, m), headers=UA, timeout=30)
            r.raise_for_status()
            j = json.loads(r.content.decode("utf-8-sig"))
            rows = parse(source, j)                         # 解析成功才寫入
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(r.content)
            time.sleep(SLEEP)
            return rows
        except Exception as e:  # noqa: BLE001
            print(f"  {source} {y}-{m:02d} attempt {attempt + 1}: {type(e).__name__}: {str(e)[:120]}", flush=True)
            time.sleep(SLEEP * (attempt + 2))
    raise SystemExit(f"{source} {y}-{m:02d} 抓取失敗 3 次，停止（重跑會從這裡接續）")


def main(start: str, end: str) -> None:
    y, m = map(int, start.split("-")); y1, m1 = map(int, end.split("-"))
    months = []
    while (y, m) <= (y1, m1):
        months.append((y, m)); y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    events = []
    for (y, m) in months:
        n = {s: len(fetch(s, y, m)) for s in ("twse_notice", "twse_disposal", "tpex_notice", "tpex_disposal")}
        print(f"{y}-{m:02d}", n, flush=True)
    for (y, m) in months:
        for s in ("twse_notice", "twse_disposal", "tpex_notice", "tpex_disposal"):
            events += fetch(s, y, m)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "events.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(events[0])); w.writeheader(); w.writerows(events)
    print("events", len(events), "→", OUT / "events.csv")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
