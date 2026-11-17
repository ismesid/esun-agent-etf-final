"""04 步驟 2：把重抓的原始檔整理成事件表，並和比賽期存檔核對。不呼叫 AI。

輸出（data/derived/progress_report_2/04/）：events.parquet（150 檔、2026-08-01～11-16）
輸出（outputs/）：events_by_source.csv、check_vs_archive.csv
"""
import glob
import hashlib
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PACK = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117"
DER = ROOT / "data/derived/progress_report_2/04"
RAW = DER / "raw"
OUTD = HERE / "outputs"
CODES = set(open(PACK / "repo_資料探勘/TZZ/隊友給的資料/tej_export/stock_codes_150.txt", encoding="utf-8").read().split())
TW = timezone(timedelta(hours=8))


def roc(s):
    d = re.sub(r"\D", "", str(s))
    return f"{int(d[:-4]) + 1911:04d}-{d[-4:-2]}-{d[-2:]}" if len(d) >= 7 else ""


def load(f):
    return json.loads(Path(f).read_text(encoding="utf-8"))["data"]


def ev(source, code, published_at, title, text, precision):
    t = re.sub(r"\r\n?", "\n", html.unescape(str(text))).replace(" ", " ").replace("\xa0", " ").strip()
    return dict(source=source, code=code, published_at=published_at, precision=precision,
                title=re.sub(r"\s+", " ", html.unescape(str(title))).strip(), text=t)


def mops():
    det = {}
    for f in glob.glob(str(RAW / "mops_detail/*.json")):
        rows = (load(f).get("result") or {}).get("data") or []
        if rows:
            det[Path(f).stem] = rows[0]
    out, miss = [], 0
    for f in sorted(glob.glob(str(RAW / "mops_list/*.json"))):
        for row in (load(f).get("result") or {}).get("data", []) or []:
            code = str(row[2]).strip()
            if code not in CODES:
                continue
            p = row[5]["parameters"]
            d = det.get(f"{p['companyId']}_{p['enterDate']}_{p['serialNumber']}")
            if d is None:
                miss += 1
                body = ""
            else:
                body = f"符合條款: 第{d[7]}款; 事實發生日: {roc(d[8])}\n{d[9] if len(d) > 9 else ''}"
            src = "twse_material" if p.get("marketKind") == "sii" else "tpex_material"
            out.append(ev(src, code, f"{roc(row[0])}T{row[1]}+08:00", row[4], f"{row[4]}\n{body}", "second"))
    print(f"重大訊息 {len(out)} 則（缺內文 {miss}）")
    return out


def table(f):
    d = load(f)
    t = d["tables"][0] if "tables" in d else d
    return t.get("fields", []), t.get("data", []) or []


def notices():
    out = []
    specs = [  # 來源, 檔名, 代號欄, 日期欄, 內文欄
        ("twse_attention", "twse_notice", "證券代號", "日期", ["注意交易資訊"]),
        ("tpex_attention", "tpex_attention", "證券代號", "公告日期", ["注意交易資訊"]),
        ("twse_disposal", "twse_punish", "證券代號", "公布日期", ["處置條件", "處置起迄時間", "處置措施", "處置內容"]),
        ("tpex_disposal", "tpex_disposal", "證券代號", "公布日期", ["處置原因", "處置起訖時間", "處置措施", "處置內容"]),
    ]
    for src, folder, kc, kd, kt in specs:
        for f in sorted(glob.glob(str(RAW / folder / "*.json"))):
            fields, rows = table(f)
            ix = {k.strip(): i for i, k in enumerate(fields)}
            for r in rows:
                code = str(r[ix[kc]]).strip()
                if code not in CODES:
                    continue
                name = re.sub(r"\(.*$", "", str(r[ix["證券名稱"]])).strip()
                body = "；".join(f"{k}：{re.sub(r'<br>', ' ', str(r[ix[k]]))}" for k in kt if k in ix)
                kind = "注意股" if "attention" in src else "處置股"
                out.append(ev(src, code, f"{roc(r[ix[kd]])}T18:00:00+08:00", f"{name}({code}) 列為{kind}", body, "date"))
    print(f"注意／處置 {len(out)} 則")
    return out


def cnyes_codes(x):
    cs = set()
    for m in x.get("market") or []:
        s = str(m.get("symbol", ""))
        if s.startswith(("TWS:", "TWO:")):
            cs.add(s.split(":")[1])
    for s in x.get("stock") or []:
        cs.add(str(s))
    return cs & CODES


def cnyes():
    out, seen = [], set()
    for f in sorted(glob.glob(str(RAW / "cnyes/*.json"))):
        for x in (load(f).get("items") or {}).get("data", []) or []:
            if not x.get("publishAt") or x["newsId"] in seen:
                continue
            seen.add(x["newsId"])
            ts = datetime.fromtimestamp(int(x["publishAt"]), TW).isoformat()
            body = re.sub(r"<[^>]+>", "", html.unescape(html.unescape(x.get("content") or "")))
            for c in sorted(cnyes_codes(x)):
                out.append(ev("cnyes", c, ts, x["title"], f"{x['title']}\n{body}", "second"))
    print(f"鉅亨 {len(seen)} 則文章，150 檔（展開代號後）{len(out)} 則")
    return out


def archive_check(E):
    """10/23 08:30～11/16 24:00：重抓 vs 存檔，按來源比則數、比對 (代號, 發布時間到分) 的重疊。"""
    a = []
    for f in glob.glob(str(PACK / "repo_資料探勘/remediation_v1/data_live/events/docs/*.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        src = d.get("feed") or ("cnyes" if "cnyes" in str(d.get("host")) else "cna")
        for c in d["codes"]:
            if c in CODES:
                a.append(dict(source=src, code=c, published_at=d["published_at"], title=d["title"]))
    A = pd.DataFrame(a)
    lo, hi = "2026-10-23T08:30", "2026-11-16T23:59:59"
    A = A[(A.published_at >= lo) & (A.published_at <= hi)]
    R = E[(E.published_at >= lo) & (E.published_at <= hi)]
    rows = []
    for s in sorted(set(A.source) | set(R.source)):
        a_, r_ = A[A.source == s], R[R.source == s]
        ka = set(zip(a_.code, a_.published_at.str[:16]))
        kr = set(zip(r_.code, r_.published_at.str[:16]))
        rows.append(dict(source=s, archive=len(a_), refetch=len(r_), key_overlap=len(ka & kr),
                         archive_only=len(ka - kr), refetch_only=len(kr - ka)))
    C = pd.DataFrame(rows)
    C.to_csv(OUTD / "check_vs_archive.csv", index=False, encoding="utf-8-sig")
    print(C.to_string(index=False))


def main():
    E = pd.DataFrame(mops() + notices() + cnyes())
    E = E.drop_duplicates(["source", "code", "published_at", "title"]).sort_values(["code", "published_at", "source"])
    E["event_id"] = [hashlib.sha1(f"{r.source}|{r.code}|{r.published_at}|{r.title}".encode()).hexdigest()[:12] for r in E.itertuples()]
    E = E.reset_index(drop=True)
    E.to_parquet(DER / "events.parquet", index=False)
    OUTD.mkdir(exist_ok=True)
    S = E.assign(month=E.published_at.str[:7]).pivot_table(index="source", columns="month", values="event_id", aggfunc="count", fill_value=0)
    S.to_csv(OUTD / "events_by_source.csv", encoding="utf-8-sig")
    print(S.to_string())
    print(f"總計 {len(E)} 則、{E.code.nunique()} 檔；文字長度中位數 {int(E.text.str.len().median())}")
    archive_check(E)


if __name__ == "__main__":
    main()
