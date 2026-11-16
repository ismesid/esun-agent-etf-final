# [p0 copy of audit_inlcude_bloombreg_2ndo/scripts/t01_exante_tests.py: only OUT/HERE changed]
"""
事前固定指令的驗收測試 (第二意見建議的驗收: 固定決策時點以前的資料, 任意改變其後價格、停牌、缺值, 指令必須逐字相同)
 T1 第二意見的探針情境 (隔日賣出均價 90/100/110) → 新模擬器的買進張數不變
 T2 真實資料: 對開發期隨機 30 個決策日, 把 d+1 以後的價格/停牌/成交均價亂改 → decide() 輸出完全相同
 T3 預算保證: band=10% 時, 真實資料開發期 0 天負現金
 T4 無效交易: 合成「現金不足」情境 → 當日交易被撤銷、警告 +1、NAV 用前一日持股
用法: python t01_exante_tests.py <repro v3 dir>
"""
import sys, os, copy, numpy as np, pandas as pd
V3 = os.path.abspath(sys.argv[1]); HERE = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "audit_inlcude_bloombreg_2ndo", "scripts"))  # [p0 copy] exante_sim imported read-only
sys.path.insert(0, V3); sys.path.insert(0, HERE); os.chdir(V3)
import compbt as CB, funnel_config as C, exante_sim as X
from common import inp, eligible
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "outputs", "p0_t01")  # [p0 copy] redirected
RES = []
def check(name, ok, detail):
    RES.append((name, "PASS" if ok else "FAIL", detail)); print(("PASS " if ok else "FAIL ") + name, "|", detail, flush=True)

# ---------- T1 探針 (自建 2 檔市場 + 固定目標, 與第二意見相同設定)
from types import SimpleNamespace
fixed = SimpleNamespace(target=lambda m, i, s, held, lam, n: {0: 0.98} if i == 0 else {1: 0.98},
                        capped_weights=CB.capped_weights)
qs = []
for sell in (90.0, 100.0, 110.0):
    dates = pd.bdate_range("2024-01-01", periods=3)
    close = pd.DataFrame(100.0, index=dates, columns=["2330", "1000"])
    vw = np.full((3, 2), 100.0); vw[2, 0] = sell
    m = SimpleNamespace(dates=dates, T=3, i2330=0, vwap=vw, trig=np.full(2, 0.98))
    P = {"close": close, "halt": close * 0, "ret_adj": close * 0}
    info = X.Info(m, P, np.zeros((3, 2)))
    o0, _ = X.decide(info, 0, {}, 1e9, 1, 20, C, fixed)
    # 第 1 天成交後的持股 (用 d+1 價格結算, 只為了得到第 2 天決策前狀態; 第 2 天的指令不能依賴 day2 價格)
    sh = {0: o0[0]}; cash = 1e9 - o0[0] * 100 * (1 + C.BUY_COST)
    o1, _ = X.decide(info, 1, sh, cash, 1, 20, C, fixed)
    qs.append(o1.get(1, 0))
check("T1_probe_order_invariant", len(set(qs)) == 1, f"隔日賣出均價 90/100/110 → 買進股數 {qs}")

# ---------- T2 真實資料擾動
P = pd.read_pickle(inp("panel.pkl")); R = pd.read_pickle("funnel_result.pkl")
EL = eligible(P, next_day=False, universe=C.UNIVERSE).to_numpy()
m = CB.Market(P, EL)
rng = np.random.default_rng(3)
dev_idx = np.where((m.dates >= "2018-08-01") & (m.dates <= "2024-12-31"))[0]
info = X.Info(m, P, R["S_cv"])
bt = X.run(m, P, R["S_cv"], "2018-08-01", "2019-03-31", 1.0, 20, C, CB)     # 取得一個真實持股狀態
same = 0; tested = 0
for i in rng.choice(dev_idx[:-30], 30, replace=False):
    sh = {j: 1000.0 * (5 + 7 * t) for t, j in enumerate(np.where(EL[i])[0][:22])}
    o_a, _ = X.decide(info, i, sh, 3e7, 1.0, 20, C, CB)
    P2 = {k: (v.copy() if hasattr(v, "copy") else v) for k, v in P.items()}
    for key in ["close", "vwap", "halt", "ret_adj"]:
        x = P2[key].to_numpy().copy()
        x[i + 1:] = x[i + 1:] * rng.uniform(0.5, 1.5, x[i + 1:].shape) if key != "halt" else (rng.random(x[i + 1:].shape) < 0.3)
        P2[key] = pd.DataFrame(x, index=P[key].index, columns=P[key].columns)
    m2 = copy.copy(m); m2.vwap = P2["vwap"].to_numpy()
    info2 = X.Info(m2, P2, R["S_cv"])
    o_b, _ = X.decide(info2, i, sh, 3e7, 1.0, 20, C, CB)
    tested += 1; same += int(o_a == o_b)
check("T2_real_data_future_perturbation", same == tested, f"{same}/{tested} 個決策日指令完全相同 (d+1 之後價格 ×U(0.5,1.5)、30% 隨機停牌)")

# ---------- T3 預算保證
bt = X.run(m, P, R["S_cv"], "2018-08-01", "2024-12-31", 1.0, 20, C, CB, band=0.10)
neg = int(bt.reasons.str.contains("neg_cash").sum())
check("T3_no_negative_cash_band10", neg == 0, f"開發期 {len(bt)} 天, 負現金 {neg} 天, 最低現金 {bt.cash.min():.4%}, 平均現金 {bt.cash.mean():.3%}")
bt.to_csv(os.path.join(OUT, "t01_T3_v3_band10_N20.csv"))

# ---------- T4 無效交易撤銷
dates = pd.bdate_range("2024-01-01", periods=4)
codes = ["2330"] + [str(1000 + k) for k in range(24)]
close = pd.DataFrame(100.0, index=dates, columns=codes)
vw = np.full((4, 25), 100.0); vw[1, :] = 140.0                                  # 建倉日成交均價大漲 40% → band=0 時現金必負
m4 = SimpleNamespace(dates=dates, T=4, i2330=0, vwap=vw, trig=np.full(25, 0.098), el=np.ones((4, 25), bool),
                     mcap=np.ones((4, 25)), caps=np.array([0.25] + [0.10] * 24), tcaps=np.array([0.235] + [0.09] * 24))
P4 = {"close": close, "halt": close * 0, "ret_adj": close * 0}
b4 = X.run(m4, P4, np.random.default_rng(0).normal(size=(4, 25)), dates[0], dates[-1], 1.0, 20, C, CB, band=0.0)
r0 = b4.iloc[0]
check("T4_invalid_day_reverted", (not r0.valid) and r0.warns == 1 and abs(r0.nav - C.CAPITAL) < 1 and r0.n == 0,
      f"day1 valid={r0.valid} reasons={r0.reasons} warns={r0.warns} nav={r0.nav:.0f} n={r0.n}")
pd.DataFrame(RES, columns=["test", "result", "detail"]).to_csv(os.path.join(OUT, "t01_exante_tests.csv"), index=False, encoding="utf-8-sig")
