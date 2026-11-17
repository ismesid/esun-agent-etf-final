r"""
月營收方向題（PREREG.md）：資料、AI 輸入、答案、對照組。
  rev_all()          月營收全集 (code, ym, rel, yoy)，同正式系統 daily._rev_history（TEJ ＋ 官方快照）
  zscores(rev)       每列的 z（與 factors.rev_yoy_z_asof 同公式）
  assemble(...)      純函式：給它包含未來資料的全集，輸出也必須不變（tests/test_revtest.py）
  truth(...)、baselines(...)
"""
from __future__ import annotations
import json, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common as C  # noqa: E402

ASOFS = ["2026-07-31", "2026-08-31", "2026-09-30", "2026-10-30"]   # 月份 t 的最後交易日
N_MONTHS = 24
EXCERPT_CHARS = 80
MAX_NEWS_CHARS = 100_000
CODE = {f"{d[0].upper()}{k}": (d, k) for d in ("up", "down") for k in (1, 2, 3)}   # U1..U3、D1..D3 → (方向, 信心)
PROMPT = os.path.join(HERE, "prompt.md")
SCHEMA = os.path.join(HERE, "schema.json")


def rev_all(asof_max: str) -> pd.DataFrame:
    """月營收全集（可用日 ≤ asof_max）。快取到 cache\rev_<asof_max>.pkl"""
    p = os.path.join(HERE, "cache", f"rev_{asof_max}.pkl")
    if os.path.exists(p):
        return pd.read_pickle(p)
    rev, _ = C.D._rev_history(C.FX.TEJ_END + pd.Timedelta(days=1), pd.Timestamp(asof_max), True)
    rev = rev[rev.code.isin(set(C.codes150()))].dropna(subset=["yoy"]).reset_index(drop=True)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    rev.to_pickle(p)
    return rev


def zscores(rev: pd.DataFrame) -> pd.DataFrame:
    """每列 (code, ym) 加上 z：與 factors.rev_yoy_z_asof 同公式（前 12 列年增率平均、標準差，至少 6 列）"""
    r = rev.sort_values(["code", "ym"]).copy()
    g = r.groupby("code")["yoy"]
    m12 = g.transform(lambda s: s.shift(1).rolling(12, min_periods=6).mean())
    s12 = g.transform(lambda s: s.shift(1).rolling(12, min_periods=6).std())
    r["z"] = (r.yoy - m12) / (s12 + 1e-9)
    return r


def month_of(asof: str) -> pd.Timestamp:
    return pd.Timestamp(asof).to_period("M").to_timestamp()


def news_window(asof: str) -> tuple[int, int]:
    first = C.td_list(str(month_of(asof).date()), asof)[0]
    return C.cutoff_ts(C.td_shift(first, -1)), C.cutoff_ts(asof)


def select_news(items: list[dict], start: int, end: int, codes150: set) -> list[dict]:
    """窗口內、去重；有 150 檔代號 → 標題＋內文開頭，沒有 → 只給標題；超過上限先刪無代號的舊新聞，再刪最舊的"""
    seen_id, seen_title, out = set(), set(), []
    for it in sorted(items, key=lambda x: (x["ts"], x["id"])):
        if not (start < it["ts"] <= end) or it["id"] in seen_id or it["title"] in seen_title:
            continue
        seen_id.add(it["id"]); seen_title.add(it["title"])
        cs = [c for c in it["codes"] if c in codes150]
        out.append(dict(id=it["id"], t=it["published_at"][5:16].replace("T", " "), codes=cs, title=it["title"],
                        excerpt=it["text"][:EXCERPT_CHARS] if cs else "", ts=it["ts"]))
    size = lambda xs: sum(len(x["title"]) + len(x["excerpt"]) + 40 for x in xs)
    while size(out) > MAX_NEWS_CHARS:
        k = next((i for i, x in enumerate(out) if not x["codes"]), 0)
        out.pop(k)
    return out


def assemble(asof: str, *, rev: pd.DataFrame, news_items: list[dict], uni: pd.DataFrame) -> tuple[str, dict]:
    """→ (輸入文字, 中繼資料)。rev、news_items 可以是全集，只取決定日以前已公布／已發布的"""
    t = month_of(asof)
    known = zscores(rev[rev.rel <= pd.Timestamp(asof)])
    assert (known.ym < t).all()
    cols = pd.period_range(end=(t - pd.offsets.MonthBegin(1)).to_period("M"), periods=N_MONTHS, freq="M").to_timestamp()
    piv = known.pivot(index="code", columns="ym", values="yoy").reindex(columns=cols)
    last = known.sort_values("ym").groupby("code").tail(1).set_index("code")
    fmt = lambda v: "NA" if not np.isfinite(v) else f"{v:+.1f}"
    lines = []
    for c, r in uni.iterrows():
        yo = piv.loc[c] if c in piv.index else pd.Series(np.nan, index=cols)
        zl = f"{last.at[c, 'z']:+.2f}（{last.at[c, 'ym']:%Y-%m}）" if c in last.index and np.isfinite(last.at[c, "z"]) else "NA"
        lines.append(f"{c} {r['name']} {r['industry']} | z={zl} | " + " ".join(fmt(v) for v in yo.to_numpy(float)))
    start, end = news_window(asof)
    news = select_news(news_items, start, end, set(uni.index))
    news_txt = "\n".join(json.dumps({k: x[k] for k in ("id", "t", "codes", "title", "excerpt")}, ensure_ascii=False) for x in news)
    text = (f"<date>決定日 {asof}（台灣時間 22:00）；要預測的月份 t = {t:%Y-%m}（下個月 1–10 日公布）</date>\n\n"
            f"<revenue>\n欄位：代號 名稱 產業 | 最新一期 z（月份） | 單月營收年增率 %，月份依序為 "
            + " ".join(f"{m:%Y-%m}" for m in cols) + "\n" + "\n".join(lines) + "\n</revenue>\n\n"
            f"<news>\n{news_txt}\n</news>\n\n請依規則輸出 JSON。")
    meta = dict(asof=asof, target_month=f"{t:%Y-%m}", news_window=[start, end], n_news=len(news),
                n_news_tagged=sum(1 for x in news if x["codes"]), news_chars=sum(len(x["title"]) + len(x["excerpt"]) for x in news),
                news_ids=[x["id"] for x in news], input_chars=len(text), input_sha256=C.sha256_text(text))
    return text, meta


def news_lookup(text: str) -> dict:
    body = text.split("<news>\n", 1)[1].split("\n</news>", 1)[0]
    out = {}
    for line in body.splitlines():
        if line.strip():
            x = json.loads(line)
            out[x["id"]] = x["title"] + ("\n" + x["excerpt"] if x["excerpt"] else "")
    return out


def uni150() -> pd.DataFrame:
    return C.universe().set_index("code")[["name", "industry"]].loc[C.codes150()]


def build(asof: str, asof_max: str) -> tuple[str, dict]:
    import news as N
    start, end = news_window(asof)
    return assemble(asof, rev=rev_all(asof_max), news_items=N.items_between(start, end), uni=uni150())


def schema() -> dict:
    codes = C.codes150()
    p = {"type": "string", "enum": list(CODE)}                  # 短代碼：指令列長度上限（Windows 32767 字）
    q = {"type": "object", "additionalProperties": False, "required": ["id", "quote"],
         "properties": {"id": {"type": "string"}, "quote": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False, "required": ["predictions", "evidence", "notes"],
            "properties": {
                "predictions": {"type": "object", "additionalProperties": False, "required": codes, "properties": {c: p for c in codes}},
                "evidence": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["code", "reason", "quotes"],
                                                        "properties": {"code": {"type": "string"}, "reason": {"type": "string"},
                                                                       "quotes": {"type": "array", "items": q}}}},
                "notes": {"type": "string"}}}


def fix(out: dict, lookup: dict, codes: list[str]) -> dict:
    """信心 3 必須有成立的引用，否則降為 2（方向不變）。缺漏的股票記為 None（不應發生：schema 必填）"""
    import validate as V
    ev = {}
    for e in out.get("evidence") or []:
        if isinstance(e, dict):
            ev.setdefault(str(e.get("code")), []).extend(q for q in (e.get("quotes") or []) if isinstance(q, dict))
    st = dict(quotes=0, quotes_ok=0, downgraded=0, missing=0)
    for qs in ev.values():
        for q in qs:
            st["quotes"] += 1; st["quotes_ok"] += V.quote_ok(q, lookup)
    pred = {}
    for c in codes:
        x = CODE.get((out.get("predictions") or {}).get(c))
        if x is None:
            pred[c] = None; st["missing"] += 1; continue
        dr, conf = x
        if conf == 3 and not (ev.get(c) and all(V.quote_ok(q, lookup) for q in ev[c])):
            conf = 2; st["downgraded"] += 1
        pred[c] = dict(dir=dr, conf=conf)
    return dict(pred=pred, stats=st)


def truth_and_baselines(rev_full: pd.DataFrame, asof: str) -> pd.DataFrame:
    """每檔：y = z_t > 0；B1 = z_{t-1} > 0；B2 = mean(z_{t-1..t-3}，缺月略過) > 0（皆用全集算 z，t-1..t-3 在決定日前都已公布）"""
    t = month_of(asof)
    z = zscores(rev_full).pivot(index="code", columns="ym", values="z")
    m = [t - pd.DateOffset(months=k) for k in (0, 1, 2, 3)]
    z = z.reindex(columns=m)
    out = pd.DataFrame(index=C.codes150())
    out["z_t"] = z[m[0]]; out["z_1"] = z[m[1]]
    out["y"] = out.z_t > 0
    out["b1"] = out.z_1 > 0
    out["b2"] = z[m[1:]].mean(axis=1) > 0            # 缺月就用有的月份平均（至少有 z_{t-1}）
    out["ok"] = out.z_t.notna() & out.z_1.notna()
    return out


if __name__ == "__main__":
    C.jdump(schema(), SCHEMA)
    print("schema →", SCHEMA)
