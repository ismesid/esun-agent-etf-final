r"""02 步驟 8-4：跟 04 對照（規格見 README 附錄 E，跑之前寫死）。

04 測試集（不遮名、Sonnet）與比賽候選（step8_funnel.csv，12 天 × 40 檔）重疊的股票日，
04 說跌的筆 − 其餘（說漲＋無影響）的每日平均異常報酬；90% 區間用 04 的股票 × 交易日雙向群集重抽樣。
判定：區間上限 < 0 且說跌 ≥ 30 筆 →「規則擋掉了有用的資訊」。
輸出：outputs/step8_4_summary.json、outputs/step8_4_units.csv
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
P04 = HERE.parent / "04_event_expectation"
sys.path.insert(0, str(P04))
import step5_analyze as S5  # noqa: E402

fun = pd.read_csv(HERE / "outputs/step8_funnel.csv", dtype=str)
n = pd.read_csv(P04 / "outputs/step5_test_named.csv", dtype={"code": str, "T": str})
n = n[(n.valid == True) & n.y.notna()]  # noqa: E712
u = fun[["trade_date", "code", "group", "card", "card_neg_any"]].rename(columns={"trade_date": "T"}).merge(n, on=["T", "code"])
u["down"] = (u.direction == "down").astype(int)


def fn(q, w):
    a, b = q.down.to_numpy() == 1, q.down.to_numpy() == 0
    if w[a].sum() == 0 or w[b].sum() == 0:
        return np.nan
    y = q.y.to_numpy()
    return float(np.average(y[a], weights=w[a]) - np.average(y[b], weights=w[b]))


est = fn(u, np.ones(len(u)))
ci, dropped = S5.twoway_ci(u, fn)
nd = int(u.down.sum())
verdict = ("規則擋掉了有用的資訊" if (ci[1] < 0 and nd >= 30)
           else "說跌少於 30 筆：只描述" if nd < 30 else "沒有證據顯示規則擋掉了有用的資訊")
summ = dict(n_candidate_units=len(fun), n_overlap_evaluable=len(u), n_down=nd, n_other=int(len(u) - nd),
            n_days=int(u["T"].nunique()), mean_down=float(u[u.down == 1].y.mean()), mean_other=float(u[u.down == 0].y.mean()),
            diff_down_minus_other=est, ci90_twoway=ci, dropped_draws=dropped, verdict=verdict,
            by_group={g: dict(n=len(x), n_down=int(x.down.sum())) for g, x in u.groupby("group")},
            on_carded_units=dict(n=int((u.card == "True").sum()), n_down=int(u[u.card == "True"].down.sum())))
u.to_csv(HERE / "outputs/step8_4_units.csv", index=False, encoding="utf-8-sig")
json.dump(summ, open(HERE / "outputs/step8_4_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
