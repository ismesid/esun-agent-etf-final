r"""
組裝 AI 每天的輸入（純文字，經 stdin 傳給 claude -p）。只含決定時間（asof 22:00）以前的資料：
  新聞：鉅亨網台股新聞，(第前 3 個交易日 22:00, asof 22:00]，去重，標題 + 內文開頭
  指數：加權指數近 60 日收盤、外資近 20 日買賣超（≤ asof）
  市場表：market.market_table(asof)（≤ asof；四因子只給排名）
  昨日目標組合：AI 自己前一天的目標（經程式修正後）
assemble() 是純函式：給它包含未來資料的全集，輸出也必須不變（tests/test_leak.py）。
"""
from __future__ import annotations
import json, os
import pandas as pd
import common as C

EXCERPT_CHARS = 200
MAX_NEWS_CHARS = 70_000          # 約 5 萬 token
NEWS_DAYS = 3
PROMPT = os.path.join(C.AI, "prompts", "system_B.md")
SCHEMA = os.path.join(C.AI, "prompts", "schema_B.json")


def news_window(asof: str) -> tuple[int, int]:
    return C.cutoff_ts(C.td_shift(asof, -NEWS_DAYS)), C.cutoff_ts(asof)


def select_news(items: list[dict], start: int, end: int, codes150: set) -> list[dict]:
    """窗口內、去重（id、標題）、超過長度上限時先刪不含 150 檔代號的舊新聞，再刪最舊的"""
    seen_id, seen_title, out = set(), set(), []
    for it in sorted(items, key=lambda x: (x["ts"], x["id"])):
        if not (start < it["ts"] <= end) or it["id"] in seen_id or it["title"] in seen_title:
            continue
        seen_id.add(it["id"]); seen_title.add(it["title"])
        out.append(dict(id=it["id"], t=it["published_at"][5:16].replace("T", " "), codes=[c for c in it["codes"] if c in codes150],
                        title=it["title"], excerpt=it["text"][:EXCERPT_CHARS], ts=it["ts"]))
    size = lambda xs: sum(len(x["title"]) + len(x["excerpt"]) + 40 for x in xs)
    while size(out) > MAX_NEWS_CHARS:
        k = next((i for i, x in enumerate(out) if not x["codes"]), 0)
        out.pop(k)
    return out


def assemble(asof: str, *, news_items: list[dict], mt: pd.DataFrame, taiex: pd.DataFrame, fnet: pd.Series,
             prev: dict | None) -> tuple[str, dict]:
    """→ (輸入文字, 中繼資料)。只取 ≤ asof 的資料（呼叫端可以給全集）"""
    t = pd.Timestamp(asof)
    start, end = news_window(asof)
    news = select_news(news_items, start, end, set(C.codes150()))
    tx = taiex[taiex.index <= t].tail(60)
    fn = fnet[fnet.index <= t].dropna().tail(20)
    trade = C.next_td(asof)
    cols = ["name", "industry", "r5", "r20", "r60", "vol20", "mcap_w", "f4_rank", "dy_rank", "fhold_rank", "rev_rank", "cntd_rank", "tradable"]
    tb = mt[cols].copy()
    for k in ("r5", "r20", "r60", "vol20"):
        tb[k] = tb[k].round(1)
    tb["mcap_w"] = tb["mcap_w"].round(2)
    for k in ("f4_rank", "dy_rank", "fhold_rank", "rev_rank", "cntd_rank"):
        tb[k] = tb[k].astype("Int64")
    tb["tradable"] = tb["tradable"].map({True: "Y", False: "N"})
    csv = tb.to_csv(index_label="code", lineterminator="\n")
    if prev:
        pv = "cash " + f"{prev['cash']:.3f}\n" + "\n".join(f"{c} {w:.3f}" for c, w in sorted(prev["weights"].items(), key=lambda x: -x[1]))
    else:
        pv = "（第一天，全現金）"
    news_txt = "\n".join(json.dumps({k: x[k] for k in ("id", "t", "codes", "title", "excerpt")}, ensure_ascii=False) for x in news)
    text = (f"<date>決定日 {asof}（台灣時間 22:00）；執行日 {trade}</date>\n\n"
            f"<index>\n加權指數收盤（近 60 日）：" + " ".join(f"{d:%m/%d}:{v:.0f}" for d, v in tx.close.items()) +
            "\n外資買賣超（億元，近 20 日）：" + " ".join(f"{d:%m/%d}:{v:+.0f}" for d, v in fn.items()) + "\n</index>\n\n"
            f"<stocks>\n{csv}</stocks>\n\n<prev_portfolio>\n{pv}\n</prev_portfolio>\n\n<news>\n{news_txt}\n</news>\n\n請依規則輸出 JSON。")
    meta = dict(asof=asof, trade_date=trade, news_window=[start, end], n_news=len(news), news_chars=sum(len(x["title"]) + len(x["excerpt"]) for x in news),
                news_ids=[x["id"] for x in news], input_sha256=C.sha256_text(text))
    return text, meta


def news_lookup(text: str) -> dict:
    """輸入文字 → {新聞 id: title + "\n" + excerpt}（引用檢查只看 AI 實際收到的文字）"""
    body = text.split("<news>\n", 1)[1].split("\n</news>", 1)[0]
    out = {}
    for line in body.splitlines():
        if line.strip():
            x = json.loads(line)
            out[x["id"]] = x["title"] + "\n" + x["excerpt"]
    return out


def build(asof: str, prev: dict | None) -> tuple[str, dict]:
    import market as M, news as N, market_public as MP
    start, end = news_window(asof)
    items = N.items_between(start, end)
    mt = M.market_table(asof)
    t0 = C.td_shift(asof, -70)
    tx = MP.taiex(t0, asof)
    fnet = MP.foreign_net_series(C.td_list(C.td_shift(asof, -25), asof))
    return assemble(asof, news_items=items, mt=mt, taiex=tx, fnet=fnet, prev=prev)


def schema() -> dict:
    """輸出格式（--json-schema）。數量、權重範圍由程式事後檢查與修正（validate.py），不放進 schema"""
    q = {"type": "object", "additionalProperties": False, "required": ["id", "quote"],
         "properties": {"id": {"type": "string"}, "quote": {"type": "string"}}}
    qs = {"type": "array", "items": q}
    codes = C.codes150()
    return {"type": "object", "additionalProperties": False,
            "required": ["market_risk", "scores", "strong_calls", "portfolio", "avoid", "themes", "notes"],
            "properties": {
                "market_risk": {"type": "object", "additionalProperties": False, "required": ["level", "reason"],
                                "properties": {"level": {"type": "string", "enum": ["低", "中", "高"]}, "reason": {"type": "string"}}},
                "scores": {"type": "object", "additionalProperties": False, "required": codes,
                           "properties": {c: {"type": "integer", "enum": [-2, -1, 0, 1, 2]} for c in codes}},
                "strong_calls": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["code", "score", "reason", "quotes"],
                                                            "properties": {"code": {"type": "string"}, "score": {"type": "integer", "enum": [-2, 2]},
                                                                           "reason": {"type": "string"}, "quotes": qs}}},
                "portfolio": {"type": "object", "additionalProperties": False, "required": ["cash", "holdings"],
                              "properties": {"cash": {"type": "number"},
                                             "holdings": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                                                     "required": ["code", "weight", "reason"],
                                                                                     "properties": {"code": {"type": "string"}, "weight": {"type": "number"},
                                                                                                    "reason": {"type": "string"}}}}}},
                "avoid": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["code", "reason", "quotes"],
                                                     "properties": {"code": {"type": "string"}, "reason": {"type": "string"}, "quotes": qs}}},
                "themes": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                      "required": ["name", "direction", "industry", "codes", "horizon_days", "reason", "quotes"],
                                                      "properties": {"name": {"type": "string"}, "direction": {"type": "string", "enum": ["看多", "看空"]},
                                                                     "industry": {"type": "string"}, "codes": {"type": "array", "items": {"type": "string"}},
                                                                     "horizon_days": {"type": "integer"}, "reason": {"type": "string"}, "quotes": qs}}},
                "notes": {"type": "string"}}}


if __name__ == "__main__":
    C.jdump(schema(), SCHEMA)
    print("schema →", SCHEMA)
