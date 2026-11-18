"""05 第五節（探索性、事後假說，11/18）：AI 是跟著新聞的樂觀敘事走，還是跟著資金動作走？

不呼叫 AI，只用已存的每日輸入（inputs.parquet）與 AI 輸出（outputs/{dev,test}_daily.csv）。
字表在看過測試集結果之後才訂（依使用者的假說），所以全部只描述、不檢定。

檢查：
 1. 每天輸入標題的多空比（排除機械式「盤中速報」）→ AI 1 日方向是否跟著走；多空比本身能不能預測隔日。
 2. AI 引用的主導新聞（drivers）裡「觀點文」的比例，跟輸入整體比。
 3. 前一個交易日外資買賣超方向（從標題解析）vs AI 方向。
輸出：outputs/sentiment_daily.csv、outputs/sentiment_summary.json

抽查後修正（第一版看過輸出後）：(a) 多空比只算「大盤層級」標題（MARKET 字表），因為偏多標題大多是個別公司財報、擴廠新聞，不是對大盤的期待；
(b) 外資方向只算含「億」的整體買賣超標題（排除個股「外資連 7 買」），並處理「賣轉買／買轉賣」；(c) 下跌字補「挫」。
"""
import json
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INP = ROOT / "data/derived/progress_report_2/05/inputs.parquet"
OUT = HERE / "outputs"

BULL = ["反彈", "回升", "上漲", "大漲", "收紅", "漲逾", "勁揚", "走高", "站回", "收復", "買點", "布局", "撿便宜", "低接", "翻倍", "暴賺",
        "V轉", "築底", "底部", "利多", "護盤", "錯殺", "機會", "轉機", "噴出", "樂觀", "看好", "抄底", "進場", "回神", "創高", "加碼"]
BEAR = ["下跌", "大跌", "挫", "崩", "跌逾", "收黑", "失守", "摜破", "跌破", "賣超", "大砍", "狂賣", "提款", "斷頭", "恐慌", "利空", "風險",
        "示警", "熊市", "逃", "疑慮", "衰退", "殺", "補跌", "重摔", "警訊", "壓力", "隱憂", "暴跌", "急跌"]
OPINION = ["風向球", "投顧", "機會", "買點", "布局", "怎麼", "該不該", "如何", "撿", "搶", "趁", "暴賺", "翻倍", "還有", "專家", "總座", "喊", "看法"]
FACT = ["盤後", "盤前要聞", "開盤", "收盤", "法人", "賣超", "買超", "營收", "法說", "財報", "EPS", "公告", "宣布", "董事會"]
MARKET = ["台股", "大盤", "加權", "指數", "盤後", "盤前", "開盤", "收盤", "風向球", "法人", "外資", "國安基金", "融資", "美股", "費半", "道瓊", "那斯達克", "股市"]
LINE = re.compile(r"^\[\d+\] (D[+-]\d) (\d\d:\d\d) (.*?)｜")
FX_SELL = re.compile(r"外資.{0,12}(賣超|大砍|狂賣|砍|提款|調節|大賣|賣)")
FX_BUY = re.compile(r"外資.{0,12}(買超|回補|狂買|加碼|大買|買)")


def tone(t):
    b, s = any(w in t for w in BULL), any(w in t for w in BEAR)
    return 1 if b and not s else -1 if s and not b else 0


def kind(t):
    if "?" in t or "？" in t or "!" in t or "！" in t or any(w in t for w in OPINION):
        return "opinion"
    if any(w in t for w in FACT):
        return "fact"
    return "other"


def titles(text):
    rows = []
    for ln in text.splitlines():
        m = LINE.match(ln)
        if m and not m.group(3).startswith("盤中速報"):
            rows.append((int(m.group(1)[1:]), m.group(2), m.group(3)))
    return rows


def foreign(rows):
    """最近一則提到外資方向的標題（D 偏移最大＝最接近 T，同日取最晚）：−1 賣、+1 買、0 沒有。"""
    best = None
    for d, hm, t in rows:
        if "外資" not in t or "億" not in t:
            continue
        s = 1 if "轉買" in t else -1 if "轉賣" in t else -1 if FX_SELL.search(t) else 1 if FX_BUY.search(t) else 0
        if s and (best is None or (d, hm) > best[0]):
            best = ((d, hm), s)
    return best[1] if best else 0


def main():
    inp = pd.read_parquet(INP)
    ai = pd.concat([pd.read_csv(OUT / f"{s}_daily.csv", encoding="utf-8-sig").assign(set=s) for s in ("dev", "test")])
    rec = []
    for _, r in inp.iterrows():
        rows = titles(r["input"])
        mk = [t for _, _, t in rows if any(w in t for w in MARKET)]
        tn = [tone(t) for t in mk]
        nb, ns = tn.count(1), tn.count(-1)
        kinds = [kind(t) for _, _, t in rows]
        a = ai[ai["T"] == r["T"]].iloc[0]
        drv = [re.sub(r"^D[+-]\d \d\d:\d\d ", "", x).strip() for x in str(a["drivers"]).split("；") if x.strip()]
        rec.append(dict(
            T=r["T"], set=r["set"], n_titles=len(rows), n_market=len(mk), n_bull=nb, n_bear=ns,
            bull_share=nb / (nb + ns) if nb + ns else None,
            opinion_share_input=kinds.count("opinion") / len(kinds),
            n_drv=len(drv), drv_opinion=sum(kind(t) == "opinion" for t in drv),
            drv_bull=sum(tone(t) == 1 for t in drv), drv_bear=sum(tone(t) == -1 for t in drv),
            foreign=foreign(rows), d1=a["d1"], r1=a["r1"], a1=a["a1"],
        ))
    D = pd.DataFrame(rec)
    D.to_csv(OUT / "sentiment_daily.csv", index=False, encoding="utf-8-sig")
    code = {"up": 1, "flat": 0, "down": -1}
    D["d1n"] = D["d1"].map(code)

    def block(X):
        out = {"n_days": int(len(X))}
        out["bull_share_by_ai_call"] = {k: round(float(g["bull_share"].mean()), 3) for k, g in X.groupby("d1")}
        out["corr_bull_share_vs_ai_call"] = round(float(X["bull_share"].corr(X["d1n"], method="spearman")), 3)
        Y = X.dropna(subset=["r1"])
        out["corr_bull_share_vs_next_return"] = round(float(Y["bull_share"].corr(Y["r1"], method="spearman")), 3)
        out["opinion_share_input_mean"] = round(float(X["opinion_share_input"].mean()), 3)
        nd = X["n_drv"].sum()
        out["drivers"] = {"n": int(nd), "opinion_share": round(float(X["drv_opinion"].sum() / nd), 3),
                          "bull": int(X["drv_bull"].sum()), "bear": int(X["drv_bear"].sum())}
        fx = X[X["foreign"] != 0]
        out["foreign"] = {"days_sell": int((fx["foreign"] < 0).sum()), "days_buy": int((fx["foreign"] > 0).sum())}
        sell = fx[fx["foreign"] < 0]
        out["foreign"]["ai_call_when_selling"] = sell["d1"].value_counts().to_dict()
        out["foreign"]["actual_when_selling"] = sell["a1"].value_counts().to_dict()
        su = sell[sell["d1"] == "up"]
        out["foreign"]["ai_up_while_selling_hit"] = f"{int((su['a1'] == 'up').sum())}/{int(su['a1'].isin(['up', 'down']).sum())}"
        return out

    S = {"note": "探索性、事後假說：字表在看過測試集結果後才訂，只描述、不檢定",
         "test": block(D[D["set"] == "test"]), "dev": block(D[D["set"] == "dev"]), "all": block(D)}
    json.dump(S, open(OUT / "sentiment_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(S, ensure_ascii=False, indent=1))
    print(D[D["set"] == "test"][["T", "n_bull", "n_bear", "bull_share", "foreign", "drv_opinion", "drv_bull", "drv_bear", "d1", "a1"]].to_string())


if __name__ == "__main__":
    main()
