# -*- coding: utf-8 -*-
"""產生「已知答案」的模擬資料，用來驗證整條管線算得對。

真實效果（每單位 e、5 日超額報酬）：revenue +3%、earnings +1.5%、policy_risk −2%、orders 0、capacity 0。
每則新聞一半效果在發布後第一個成交均價就反映（交易不到），所以正確做法應估到約真實值的一半；
舊版用發布日期當事件日，盤中/盤後新聞會被當成『當天早上就知道』，會高估（＝前視偏誤）。
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(7)
out = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/data")
(out / "raw").mkdir(parents=True, exist_ok=True)
(out / "processed").mkdir(parents=True, exist_ok=True)

stocks = [str(1100 + i * 7) for i in range(40)]
dates = pd.bdate_range("2024-01-02", "2026-10-14")
dates = dates[~dates.isin(pd.to_datetime(["2026-10-09"]))]
T, N = len(dates), len(stocks)
TRUE_G = {"revenue": 0.03, "earnings": 0.015, "policy_risk": -0.02, "orders": 0.0, "capacity": 0.0}

ret = rng.normal(0.0003, 0.012, (T, 1)) + rng.normal(0, 0.018, (T, N))
arts = []
aid = 0
for k in range(2200):
    i = rng.integers(N)
    t = int(rng.integers(5, T - 15))
    etype = rng.choice(list(TRUE_G), p=[0.4, 0.15, 0.15, 0.15, 0.15])
    hour = rng.choice([7, 13, 19])                  # 盤前 / 盤中 / 盤後
    pub = dates[t] + pd.Timedelta(hours=int(hour), minutes=int(rng.integers(0, 59)))
    if etype == "revenue":
        yoy = round(float(rng.normal(10, 30)), 1)
        e_true = np.tanh(yoy / 30)
        title = f"公司{stocks[i]} {((pub.month - 2) % 12) + 1}月營收{'年增' if yoy >= 0 else '年減'}{abs(yoy)}%"
    else:
        e_true = float(np.clip(rng.normal(0, 0.6), -1, 1))
        yoy = np.nan
        title = f"公司{stocks[i]} {etype} 消息 編號{k} {'利多' if e_true > 0 else '利空'}"
    total = TRUE_G[etype] * e_true
    # 發布後的第一個成交均價就反映一半（任何人都交易不到）；另一半在之後 5 天慢慢反應。
    # 盤前(07點)消息：第一個均價是當天；盤中(13點)/盤後(19點)：當天均價大多在消息前，第一個是隔天。
    f = t if hour < 9 else t + 1
    ret[f, i] += total * 0.5
    for d in range(1, 6):
        ret[min(f + d, T - 1), i] += total * 0.5 / 5
    s = float(np.clip(e_true + rng.normal(0, 0.25), -1, 1))
    utc = lambda ts: (ts - pd.Timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S")   # FinMind 存 UTC
    row = dict(stock_id=stocks[i], published_at_source=utc(pub), title=title,
               description="", url=f"https://example.com/{aid}", source="sim", event_type=etype,
               rule_event_type=etype, is_company_specific=True, sentiment="positive" if s > 0 else "negative",
               sentiment_score=round(s, 3), confidence=round(float(rng.uniform(0.6, 0.95)), 2),
               model_status="ok", true_e=e_true)
    arts.append(dict(row, article_id=f"a{aid}")); aid += 1
    if rng.random() < 0.3:                          # 隔天轉載（同事件，不該重算）
        pub2 = pub + pd.Timedelta(days=1)
        arts.append(dict(row, article_id=f"a{aid}", published_at_source=utc(pub2),
                         title=row["title"] + " 轉載")); aid += 1
for k in range(300):                                # 行情雜訊新聞，應被排除
    i, t = rng.integers(N), int(rng.integers(0, T))
    arts.append(dict(stock_id=stocks[i], published_at_source=(dates[t] + pd.Timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S"),
                     title=f"公司{stocks[i]}股價走勢{k}", description="", url="", source="sim", event_type="market_price",
                     rule_event_type="market_price", is_company_specific=False, sentiment="neutral",
                     sentiment_score=0, confidence=0.5, model_status="ok", article_id=f"a{aid}")); aid += 1

logp = np.cumsum(ret, axis=0) + np.log(100)
vwap = np.exp(logp)
prices = pd.DataFrame({"date": np.repeat(dates.strftime("%Y-%m-%d"), N), "stock_id": np.tile(stocks, T),
                       "vwap": vwap.ravel(), "close": vwap.ravel()})
prices.to_csv(out / "raw" / "prices.csv", index=False)
pd.DataFrame(arts).to_csv(out / "processed" / "classified_events.csv", index=False, encoding="utf-8-sig")
pd.DataFrame({"stock_id": stocks}).to_csv(out / "universe.csv", index=False)
print("模擬：", len(arts), "篇文章，", N, "檔，", T, "個交易日。真實 G：", TRUE_G)
