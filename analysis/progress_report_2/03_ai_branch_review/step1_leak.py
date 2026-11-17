"""03 步驟 1-a、1-b：訓練資料截止日（標準 3-2）與防偷看（標準 3-3），84 份存檔全部檢查。

定義見 README「步驟 1-a」「步驟 1-b」。不呼叫任何 AI，只讀存檔。
輸出：outputs/step1_leak_runs.csv（每份存檔一列）、step1_leak_news_flags.csv（違規／無法驗證／時間不一致）、
      step1_excerpt_dates.csv（補充：摘錄裡晚於決定日的日期）、step1_leak_summary.json
"""
import datetime as dt
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "01_performance"))
import e0_rebuild as E  # noqa: E402  （設定比賽程式路徑、FX.live_day）

AB = E.PACK / "esun-agent-fund/ai_branch"
OUT = HERE / "outputs"
TZ = dt.timezone(dt.timedelta(hours=8))
CUTOFF = dt.datetime(2026, 6, 30, 23, 59, 59, tzinfo=TZ)  # 官方只到月（Jun 2026），保守取月底
TOL = 0.15  # r5 吻合容差（百分點）
GROUPS = [("B", "sonnet", AB / "runs/sonnet"), ("B", "opus", AB / "runs/opus"),
          ("REV", "sonnet", AB / "revtest/runs/sonnet"), ("REV", "opus", AB / "revtest/runs/opus")]


def jload(p):
    return json.load(open(p, encoding="utf-8"))


def section(text, tag):
    m = re.search(rf"<{tag}>\n(.*?)\n</{tag}>", text, re.S)
    return m.group(1) if m else ""


def news_cache():
    d = {}
    for f in sorted(glob.glob(str(AB / "cache/cnyes/*.json"))):
        for it in jload(f)["items"]:
            d[str(it["newsId"])] = int(it["publishAt"])
    return d


# ---------- 價格：到決定日 vs 到下一交易日的 5 日報酬 ----------
def price_returns():
    """回傳 (日報酬 DataFrame, 來源標記)：≤10/14 用 TEJ ret_adj；之後用官方原始檔收盤價比（不含除權息調整）。"""
    P = pd.read_pickle(ROOT / "data/tej/panel.pkl")
    tej = P["ret_adj"]
    raw_days = sorted(Path(f).name[:10] for f in glob.glob(str(E.RAW / "twse_quotes/*.raw")))
    live_days = [d for d in raw_days if d > str(E.FX.TEJ_END.date())]
    closes = {}
    for d in [str(E.FX.TEJ_END.date())] + live_days:
        try:
            df, _, _, _ = E.FX.live_day(d, offline=True)
        except Exception:  # noqa: BLE001
            continue
        if len(df):
            closes[pd.Timestamp(d)] = df["close"]
    C = pd.DataFrame(closes).T.sort_index()
    live = (C / C.shift(1) - 1).iloc[1:]
    return tej, live


def r5_check(text, asof, tej, live):
    rows = section(text, "stocks").splitlines()
    tab = pd.DataFrame([r.split(",") for r in rows[1:]], columns=rows[0].split(",")).set_index("code")
    r5 = pd.to_numeric(tab["r5"], errors="coerce")
    t = pd.Timestamp(asof)
    # TEJ 到 10/14，之後接官方檔；5 日窗口跨界（10/15–10/20）就兩段混用
    src = pd.concat([tej, live[live.index > tej.index[-1]].reindex(columns=tej.columns)])
    days = src.index
    if t not in days:
        return dict(r5_src=None)
    i = days.get_loc(t)
    out = dict(r5_src="TEJ" if t <= tej.index[-1] else "live")
    for lab, end in (("asof", i), ("next", i + 1)):
        if end >= len(days) or end - 4 < 0:
            out[f"r5_match_{lab}"] = np.nan
            continue
        R = src.iloc[end - 4:end + 1]
        calc = ((1 + R.fillna(0)).prod() - 1) * 100
        both = pd.concat([r5, calc.reindex(r5.index)], axis=1).dropna()
        out[f"r5_match_{lab}"] = float((abs(both.iloc[:, 0] - both.iloc[:, 1]) <= TOL).mean())
        out[f"r5_n_{lab}"] = len(both)
    return out


DATE_RE = re.compile(r"(?<![\d/.])(1[0-2]|0?[1-9])\s*(?:/|月)\s*(3[01]|[12]\d|0?[1-9])(?:\s*日)?(?![\d/.%])")


def main():
    OUT.mkdir(exist_ok=True)
    cache = news_cache()
    tej, live = price_returns()
    runs, flags, exdates = [], [], []
    for grp, tag, base in GROUPS:
        for d in sorted(p for p in base.iterdir() if p.is_dir()):
            asof = d.name
            dl = dt.datetime.fromisoformat(asof).replace(hour=22, tzinfo=TZ)
            raw = (d / "input.txt").read_bytes()
            text = raw.decode("utf-8")
            meta, imeta = jload(d / "meta.json"), jload(d / "input_meta.json")
            sha = hashlib.sha256(raw).hexdigest()
            row = dict(group=grp, tag=tag, asof=asof, model=meta.get("model"),
                       called_at=jload(d / "cli.json").get("_at"),
                       sha_ok=(sha == meta["input_sha256"] == imeta["input_sha256"]))
            # 新聞
            items = [json.loads(x) for x in section(text, "news").splitlines() if x.strip().startswith("{")]
            pubs, n_viol, n_unk, n_tmis = [], 0, 0, 0
            for it in items:
                nid = it["id"].lstrip("N")
                if nid not in cache:
                    n_unk += 1
                    flags.append(dict(group=grp, tag=tag, asof=asof, id=it["id"], kind="無法驗證", t_input=it.get("t")))
                    continue
                pub = dt.datetime.fromtimestamp(cache[nid], TZ)
                pubs.append(pub)
                if pub >= dl:
                    n_viol += 1
                    flags.append(dict(group=grp, tag=tag, asof=asof, id=it["id"], kind="違規", t_input=it.get("t"),
                                      publish=pub.isoformat(), title=it.get("title")))
                if it.get("t") and it["t"] != pub.strftime("%m-%d %H:%M"):
                    n_tmis += 1
                    flags.append(dict(group=grp, tag=tag, asof=asof, id=it["id"], kind="時間不一致", t_input=it["t"],
                                      publish=pub.isoformat(), title=it.get("title")))
                for m in DATE_RE.finditer((it.get("title") or "") + " " + (it.get("excerpt") or "")):
                    try:
                        x = dt.date(int(asof[:4]), int(m.group(1)), int(m.group(2)))
                    except ValueError:
                        continue
                    if dt.date.fromisoformat(asof) < x <= dt.date.fromisoformat(asof) + dt.timedelta(days=60):
                        s = (it.get("title") or "") + " " + (it.get("excerpt") or "")
                        exdates.append(dict(group=grp, tag=tag, asof=asof, id=it["id"], date=x.isoformat(),
                                            context=s[max(0, m.start() - 40):m.end() + 40]))
            row.update(n_news=len(items), n_news_meta=imeta.get("n_news"), news_viol=n_viol, news_unverified=n_unk,
                       news_time_mismatch=n_tmis,
                       news_first=min(pubs).isoformat() if pubs else None,
                       news_last=max(pubs).isoformat() if pubs else None,
                       news_in_cutoff_month=sum(p <= CUTOFF for p in pubs))
            # 指數、外資、營收、市場表
            if grp == "B":
                ds = re.findall(r"(\d{2})/(\d{2}):", section(text, "index"))
                last = max(f"{asof[:4]}-{a}-{b}" for a, b in ds)
                row.update(index_last=last, index_viol=int(last > asof))
                row.update(r5_check(text, asof, tej, live))
                ma, mn = row.get("r5_match_asof"), row.get("r5_match_next")
                row["price_viol"] = int(pd.notna(ma) and pd.notna(mn) and mn > ma)
            else:
                hdr = section(text, "revenue").splitlines()[0]
                last_m = re.findall(r"\d{4}-\d{2}", hdr)[-1]
                target = re.search(r"t = (\d{4}-\d{2})", text).group(1)
                row.update(rev_last_month=last_m, target_month=target, rev_viol=int(last_m >= target))
            runs.append(row)
    R = pd.DataFrame(runs)
    R.to_csv(OUT / "step1_leak_runs.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(flags).to_csv(OUT / "step1_leak_news_flags.csv", index=False, encoding="utf-8-sig")
    X = pd.DataFrame(exdates)
    X.to_csv(OUT / "step1_excerpt_dates.csv", index=False, encoding="utf-8-sig")

    S = {"n_runs": len(R), "by_group": R.groupby(["group", "tag"]).size().to_dict()}
    S = {k: ({"/".join(kk): vv for kk, vv in v.items()} if isinstance(v, dict) else v) for k, v in S.items()}
    S["sha_all_ok"] = bool(R.sha_ok.all())
    S["n_news_items"] = int(R.n_news.sum())
    S["n_news_meta_mismatch"] = int((R.n_news != R.n_news_meta).sum())
    S["news_viol"] = int(R.news_viol.sum())
    S["news_unverified"] = int(R.news_unverified.sum())
    S["news_time_mismatch"] = int(R.news_time_mismatch.sum())
    B, V = R[R.group == "B"], R[R.group == "REV"]
    S["index_viol"] = int(B.index_viol.sum())
    S["price_viol"] = int(B.price_viol.sum())
    S["price_checked_days"] = int(B.r5_match_asof.notna().sum())
    for src in ("TEJ", "live"):
        b = B[B.r5_src == src]
        S[f"r5_match_{src}"] = dict(days=len(b), asof_mean=round(float(b.r5_match_asof.mean()), 4),
                                    next_mean=round(float(b.r5_match_next.mean()), 4),
                                    asof_min=round(float(b.r5_match_asof.min()), 4))
    S["rev_viol"] = int(V.rev_viol.sum())
    S["violations_total"] = S["news_viol"] + S["index_viol"] + S["price_viol"] + S["rev_viol"]
    S["excerpt_later_dates"] = len(X)
    # 3-2
    S["cutoff_assumed"] = CUTOFF.isoformat()
    for g in ("B", "REV"):
        r = R[R.group == g]
        S[f"cutoff_{g}"] = dict(first_news=min(r.news_first), first_asof=min(r["asof"]),
                                news_in_cutoff_month=int(r.news_in_cutoff_month.sum()),
                                runs_with_cutoff_news=r.loc[r.news_in_cutoff_month > 0, ["tag", "asof"]].values.tolist(),
                                passed=bool(min(r.news_first) > CUTOFF.isoformat()))
    json.dump(S, open(OUT / "step1_leak_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(S, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
