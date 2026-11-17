"""05 步驟 1：每個交易日 T 的輸入（T 日 08:30 前 3 個日曆天的鉅亨台股新聞標題＋摘要）。來源：04 重抓的列表。
輸出：data/derived/progress_report_2/05/inputs.parquet（T、set、n_news、input、sha）
"""
import glob
import hashlib
import html
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RAW = ROOT / "data/derived/progress_report_2/04/raw/cnyes"
OUT = ROOT / "data/derived/progress_report_2/05"
TW = timezone(timedelta(hours=8))
QUOTES = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117/repo_資料探勘/remediation_v1/data_live/raw/twse_quotes"


def trading_days():
    P = pd.read_pickle(ROOT / "data/tej/panel.pkl")
    tej = [d.strftime("%Y-%m-%d") for d in P["ret_adj"].index if d >= pd.Timestamp("2026-09-01")]
    live = sorted(os.path.basename(f)[:10] for f in glob.glob(str(QUOTES / "*.raw")))
    days = sorted(set(tej) | {d for d in live if "2026-10-14" < d <= "2026-11-16"})
    return days


def news():
    rows, seen = [], set()
    for f in sorted(glob.glob(str(RAW / "*.json"))):
        for it in json.load(open(f, encoding="utf-8"))["data"]["items"]["data"]:
            if it["newsId"] in seen:
                continue
            seen.add(it["newsId"])
            txt = re.sub(r"<[^>]+>", "", html.unescape(html.unescape(it.get("content") or "")))
            txt = re.sub(r"\s+", " ", txt).strip()
            rows.append(dict(t=datetime.fromtimestamp(int(it["publishAt"]), TW), title=it["title"].strip(), summary=txt[:120], newsId=str(it["newsId"])))
    return pd.DataFrame(rows).sort_values("t").reset_index(drop=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    N = news()
    out = []
    for T in trading_days():
        cut = datetime.fromisoformat(T + "T08:30:00+08:00")
        x = N[(N.t > cut - timedelta(days=3)) & (N.t <= cut)]
        Td = cut.date()
        lines = []
        for i, r in enumerate(x.itertuples(), 1):
            dd = (r.t.date() - Td).days
            lines.append(f"[{i}] D{dd:+d} {r.t:%H:%M} {r.title}｜{r.summary}")
        text = "\n".join(lines)
        s = "dev" if T <= "2026-10-23" else "test"
        out.append(dict(T=T, set=s, n_news=len(x), chars=len(text), input=text, sha=hashlib.sha256(text.encode()).hexdigest()))
    df = pd.DataFrame(out)
    tt = df.loc[df.set == "test", "T"].tolist()
    assert len(tt) == 15 and tt[0] == "2026-10-27" and tt[-1] == "2026-11-16", tt  # 審查：測試集正好 10/27～11/16 的 15 天
    df.to_parquet(OUT / "inputs.parquet")
    print(df.groupby("set").agg(days=("T", "size"), news=("n_news", "mean"), chars=("chars", "mean")))
    print("沒有新聞的日子", df[df.n_news == 0]["T"].tolist())


if __name__ == "__main__":
    main()
