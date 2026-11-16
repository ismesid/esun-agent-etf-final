"""
Phase 3: 只用過去資料的 expanding walk-forward, 重產 V3 選擇機制分數 (取代舊 S_cv; RM-35/36)。
沿用審計副本中 V3 原程式 (11_funnel.py 第 3–4 關、11_funnel_v3.py 頂部條件/主要因子規則), 以 exec 逐字載入, 不改邏輯;
本檔只改「哪些日期可以用來訓練」:
  - 正式評估窗: 測試年 2020..2024 (年初重訓); 2025-01-01..2026-10-14 為「已查看診斷」(訓練截止 2024-12-31)
  - 訓練列 d: d ≥ 2018-08-01 (2018/7 名單前視只作暖機, RM-30) 且 label_available_at(d) ≤ cutoff
      label_available_at = d+1+H_max 交易日收盤 (H_max = 20) → d ≤ cutoff_idx − 21   (未成熟標籤不入訓練, RM-34)
  - 第 5 關 (折數一致): 在訓練窗內以年分塊重跑 3–4 關 (purge 21 / embargo 60, 同 V3), 門檻 = ceil(5/7 × 內層折數)
  - MOM_12_1 判斷 (V3 規則): 在訓練窗內各內層年塊上, 以新引擎 (λ=1, N=25, research_total_return) 比較 A/B;
      B 年化較高且勝出塊比例 ≥ 4/7 → 用 B
  - λ=1、N=22 不再選 (凍結值; λ 為 V3 事後選出, 已揭露)
同時以相同折內權重 (訓練期 |IC5|) 產生預註冊的固定集合分數: F4 (DY,F_HOLD,REV_YOY_Z,CNTD60)、F4 去一 ×4、S4 (DY,EP,MOM_12_1,REV_YOY_Z)
輸出 outputs/p3/: fold_manifest.csv, fold_factor_table.csv, wf_scores.pkl, deployment_selection.json, p3_walkforward.log
"""
import os, sys, json, math, time, hashlib, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
OUT = os.path.join(RV, "outputs", "p3"); os.makedirs(OUT, exist_ok=True)
from src.engine.data import V3R, load_market
from src.engine.decide import EngineConfig
from src.engine.run import simulate
LOG = open(os.path.join(OUT, "p3_walkforward.log"), "w", encoding="utf-8")
def say(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); LOG.write(s + "\n"); LOG.flush()

HERE_CWD = os.getcwd(); os.chdir(V3R); sys.path.insert(0, V3R)
src = open("11_funnel.py", encoding="utf-8").read().split("# ------------------------------------------------------------------ 開發期")[0]
exec(src)                                                     # names, dates, IC, Q, RK, run_gates, score_from, EL_SEL, T, N ...
v3 = open("11_funnel_v3.py", encoding="utf-8").read()
blk = v3.split("# ------------------------------------------------------------------ 頂部條件用的逐日序列")[1].split("# ------------------------------------------------------------------ 第 3–4 關: 全期 + 折")[0]
ROLE = {n: C.logic_of(n) for n in names}
MAINC = [n for n in names if ROLE[n][2] == "主要候選" and ROLE[n][3]]
GRP = {n: C.family_group(n) for n in names}
exec(blk)                                                     # top_series, TT, toptail, pick_main_v3, ab_sets
os.chdir(HERE_CWD)
say("loaded funnel code; candidates", len(names), "main-candidates", len(MAINC))

HMAX = max(C.HORIZONS)
START = pd.Timestamp("2018-08-01")
didx = np.arange(T)
md, Pm = load_market("pit", "cash")
assert list(md.dates) == list(dates) and md.codes == codes


def train_mask(cutoff):
    ci = int(np.searchsorted(dates.values, np.datetime64(pd.Timestamp(cutoff)), side="right")) - 1
    return (dates >= START) & (didx <= ci - (HMAX + 1)), ci


def inner_gate5(train):
    tr_dates = dates[train]; years = sorted(set(tr_dates.year))
    blocks = [(y, (dates.year == y) & train) for y in years if ((dates.year == y) & train).sum() >= 60]
    sel = {}
    for y, b in blocks:
        bi = np.where(b)[0]; lo, hi = max(bi[0] - C.PURGE, 0), min(bi[-1] + C.EMBARGO, T - 1)
        blocked = np.zeros(T, bool); blocked[lo:hi + 1] = True
        g = run_gates(train & ~blocked)
        sel[y] = {n: int(g["sign"][n]) for n in g["selected"]}
    k = len(blocks); need = math.ceil(5 / 7 * k) if k else 99
    freq = pd.Series({n: sum(n in s for s in sel.values()) for n in names})
    signc = pd.Series({n: len({s[n] for s in sel.values() if n in s}) <= 1 for n in names})
    return freq, signc, need, sel, blocks


def pick_main_wf(g, train, freq, signc, need):
    old = C.GATE5_MIN_FOLDS; C.GATE5_MIN_FOLDS = need
    try:
        return pick_main_v3(g, train, freq, signc)
    finally:
        C.GATE5_MIN_FOLDS = old


def mom_decision(main, g, train, blocks):
    A, Bs = ab_sets(main)
    sg = g["sign"].copy(); sg[C.MOM_NAME] = 1.0 if np.isnan(sg.get(C.MOM_NAME, np.nan)) else sg[C.MOM_NAME]
    wins, ra, rb = 0, [], []
    for y, b in blocks:
        bi = np.where(b)[0]
        if len(bi) < 60: continue
        SA = score_from(A, sg, g["weight"], b); SB = score_from(Bs, sg, g["weight"], b)
        a0, a1 = dates[bi[0]], dates[bi[-1]]
        oa, _, _ = simulate(md, SA, a0, a1, EngineConfig(n=25), dividend_mode="research_total_return")
        ob, _, _ = simulate(md, SB, a0, a1, EngineConfig(n=25), dividend_mode="research_total_return")
        x, z = (1 + oa.ret).prod() - 1, (1 + ob.ret).prod() - 1; ra.append(x); rb.append(z); wins += int(z > x)
    keep = bool(ra) and np.mean(rb) > np.mean(ra) and wins / len(ra) >= C.MOM_MIN_FOLDS / 7
    return keep, A, Bs, dict(blocks=len(ra), wins_B=wins, mean_A=float(np.mean(ra)) if ra else None, mean_B=float(np.mean(rb)) if rb else None)


FIXED = {"F4": ["DY", "F_HOLD", "REV_YOY_Z", "CNTD60"], "S4": ["DY", "EP", "MOM_12_1", "REV_YOY_Z"]}
for k in list(FIXED["F4"]):
    FIXED[f"F4_minus_{k}"] = [x for x in FIXED["F4"] if x != k]
FIXED_SIGN = {"DY": 1, "F_HOLD": 1, "REV_YOY_Z": 1, "CNTD60": 1, "EP": 1, "MOM_12_1": 1}       # main_factors.csv「越大越好」; EP/MOM 文獻方向

folds = [(str(y), f"{y - 1}-12-31", f"{y}-01-01", f"{y}-12-31", "formal") for y in range(2020, 2025)]
folds += [("2025-26_viewed", "2024-12-31", "2025-01-01", "2026-10-14", "diagnostic_viewed")]
SC = {k: np.full((T, N), np.nan) for k in ["V3_WF"] + list(FIXED)}
man, ftab = [], []
t0 = time.time()
for nm, cutoff, a, b, role in folds:
    train, ci = train_mask(cutoff); test = (dates >= a) & (dates <= b)
    assert not (train & test).any() and dates[train].max() < pd.Timestamp(a)
    g = run_gates(train, detail=True)
    freq, signc, need, inner_sel, blocks = inner_gate5(train)
    main, how, info = pick_main_wf(g, train, freq, signc, need)
    keep, A, Bs, mstat = mom_decision(main, g, train, blocks)
    final = Bs if keep else A
    sg = g["sign"].copy(); sg[C.MOM_NAME] = 1.0 if np.isnan(sg.get(C.MOM_NAME, np.nan)) else sg[C.MOM_NAME]
    SC["V3_WF"][test] = score_from(final, sg, g["weight"], test)[test]
    for k, fs in FIXED.items():
        SC[k][test] = score_from(fs, pd.Series(FIXED_SIGN), g["weight"], test)[test]
    last_train = dates[train].max()
    man.append(dict(fold=nm, role=role, train_start=str(dates[train].min().date()), train_last_row=str(last_train.date()),
                    train_last_label_end=str(dates[min(int(np.where(dates == last_train)[0][0]) + 1 + HMAX, T - 1)].date()),
                    cutoff=cutoff, test_start=a, test_end=b, train_rows=int(train.sum()), inner_blocks=len(blocks), gate5_need=need,
                    gate4_selected=";".join(g["selected"]), main_rule=";".join(main), mom_keep=keep, mom_stat=json.dumps(mstat),
                    final_factors=";".join(final), weights=";".join(f"{n}:{g['weight'][n]:.4f}" for n in final)))
    for n in set(g["selected"]) | set(final) | set(sum(FIXED.values(), [])):
        ftab.append(dict(fold=nm, factor=n, family=GRP.get(n), sign=float(g["sign"][n]), IC5_train=float(g["table"].IC5[n]),
                         t5_NW_train=float(g["table"].t5_NW[n]), gate3b=bool(g["table"].gate3b_pass[n]), gate4_kept=n in g["selected"],
                         inner_freq=int(freq[n]), sign_consistent=bool(signc[n]), in_main=n in main, in_final=n in final))
    say(f"[{nm}] cutoff {cutoff} train {man[-1]['train_start']}..{man[-1]['train_last_row']} ({int(train.sum())} rows) "
        f"inner {len(blocks)} need {need} | gate4 {g['selected']} | main {main} | MOM keep {keep} {mstat} | {time.time() - t0:.0f}s")
pd.DataFrame(man).to_csv(os.path.join(OUT, "fold_manifest.csv"), index=False, encoding="utf-8-sig")
pd.DataFrame(ftab).to_csv(os.path.join(OUT, "fold_factor_table.csv"), index=False, encoding="utf-8-sig")
pd.to_pickle({"scores": SC, "dates": dates, "codes": codes, "folds": man}, os.path.join(OUT, "wf_scores.pkl"))

# 部署選擇: 以目前最新的成熟標籤重訓 (與歷史成績分開, 不是 OOS)
train, ci = train_mask(str(dates[-1].date()))
g = run_gates(train, detail=True); freq, signc, need, _, blocks = inner_gate5(train)
main, how, _ = pick_main_wf(g, train, freq, signc, need); keep, A, Bs, mstat = mom_decision(main, g, train, blocks)
dep = dict(train_start=str(dates[train].min().date()), train_last_row=str(dates[train].max().date()), main=main, mom_keep=keep,
           final=Bs if keep else A, weights={n: float(g["weight"][n]) for n in (Bs if keep else A)}, mom_stat=mstat,
           note="部署用重訓; 用到 2025–26 已查看資料; 不是歷史 OOS 成績")
json.dump(dep, open(os.path.join(OUT, "deployment_selection.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
say("deployment", dep)
h = hashlib.sha256(np.nan_to_num(SC["V3_WF"]).tobytes()).hexdigest(); say("V3_WF score sha256", h, "done", f"{time.time() - t0:.0f}s")
