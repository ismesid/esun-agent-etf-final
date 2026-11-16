"""
P9 原漏斗包裝 (計畫 §5.6): 以 exec 逐字載入 scripts/p3_walkforward.py 的載入段 (其內再 exec V3 原程式), 只做三處字串插樁:
  1. exec(11_funnel) 之後呼叫 _p9_hook(globals()) — subset 模式依位置同步取子集 (R3b-ii)、A101 覆寫 (V3_TEJ_A101)
  2. MAINC 與候選池取交集
  3. inner_gate5 內的 run_gates 傳入 pool
其餘 (3–5 關、頂部條件、主要因子規則、MOM A/B、score_from) 全部是原程式。每個變體須在獨立行程執行 (會改 funnel_config 模組狀態)。
"""
from __future__ import annotations
import json, os, time
import numpy as np, pandas as pd
from . import p9_common as PC

P3 = os.path.join(PC.RV, "scripts", "p3_walkforward.py")
FOLDS = [(str(y), f"{y - 1}-12-31", f"{y}-01-01", f"{y}-12-31", "formal") for y in range(2020, 2025)]
FOLDS += [("2025-26_viewed", "2024-12-31", "2025-01-01", "2026-10-14", "diagnostic_viewed")]


def _patch(code):
    pre = code.split("FIXED = {")[0]
    reps = [
        ('LOG = open(os.path.join(OUT, "p3_walkforward.log"), "w", encoding="utf-8")', 'LOG = open(os.devnull, "w")'),
        ("exec(src)  ", "exec(src); _p9_hook(globals())  "),
        ('MAINC = [n for n in names if ROLE[n][2] == "主要候選" and ROLE[n][3]]',
         'MAINC = [n for n in names if ROLE[n][2] == "主要候選" and ROLE[n][3] and (_P9_POOL is None or n in _P9_POOL)]'),
        ("g = run_gates(train & ~blocked)", "g = run_gates(train & ~blocked, pool=_P9_POOL)"),
        ("exec(blk)", "_p9_trunc(globals()); exec(blk)"),
    ]
    for a, b in reps:
        assert pre.count(a) == 1, f"patch anchor not unique/found: {a!r}"
        pre = pre.replace(a, b)
    return pre


def load(pool=None, subset=False, a101_main=False, truncate=None):
    """pool: 候選清單 (None = 全部); subset: 改用「依位置取子集」實作 (此時 run_gates 不傳 pool); a101_main: A101 改為主要候選且可核對"""
    pool_set = set(pool) if pool is not None else None

    def hook(G):
        C = G["C"]
        if a101_main:
            for i, (pat, fam, why, role) in enumerate(C.LOGIC):
                if pat == r"^A101_": C.LOGIC[i] = (pat, fam, why, "主要候選")
            orig = C.logic_of
            def logic_of(name, _o=orig):
                fam, why, role, chk = _o(name)
                return fam, why, role, True if name.startswith("A101_") else chk
            C.logic_of = logic_of                      # family_group 以模組全域名稱呼叫 logic_of → 生效
        if subset:
            assert pool_set is not None
            idx = [j for j, n in enumerate(G["names"]) if n in pool_set]
            assert len(idx) == len(pool_set), "pool 有不在快取 names 的因子"
            G["Q"] = G["Q"][:, idx, :]; G["CORR"] = G["CORR"][:, idx][:, :, idx]
            G["names"] = [G["names"][j] for j in idx]
            G["IC"] = {k: v[G["names"]] for k, v in G["IC"].items()}; G["AC5"] = G["AC5"][G["names"]]
            G["prior_names"] = [n for n in G["names"] if n in G["PRIOR"]]
            G["explore_names"] = [n for n in G["names"] if n not in G["PRIOR"]]

    def trunc(G):
        """T5 (V3_TEJ): 同 p3_truncation_check — cutoff 之後的 IC/Q/AC5/CORR/標籤/排名設為 NaN (在計算 TT 之前)"""
        if truncate is None: return
        cut = G["dates"] > pd.Timestamp(truncate)
        for k in list(G["IC"]): G["IC"][k] = G["IC"][k].copy(); G["IC"][k].loc[cut] = np.nan
        G["Q"] = G["Q"].copy(); G["Q"][cut] = np.nan
        G["AC5"] = G["AC5"].copy(); G["AC5"].loc[cut] = np.nan
        G["CORR"] = G["CORR"].copy(); G["CORR"][np.asarray(pd.DatetimeIndex(G["CD"]) > pd.Timestamp(truncate))] = np.nan
        G["L5R"] = G["L5R"].copy(); G["L5R"][cut] = np.nan; G["LAB5"] = G["LAB5"].copy(); G["LAB5"][cut] = np.nan
        G["_RK_full"] = {n: G["RK"][n].copy() for n in G["RK"]}
        for n in G["RK"]: G["RK"][n] = G["RK"][n].copy(); G["RK"][n][cut] = np.nan

    G = {"__file__": P3, "__name__": "p9_funnel", "_p9_hook": hook, "_p9_trunc": trunc,
         "_P9_POOL": None if subset else pool_set}
    cwd = os.getcwd()
    try:
        exec(compile(_patch(open(P3, encoding="utf-8").read()), P3, "exec"), G)
    finally:
        os.chdir(cwd)
    return G


def run_folds(G, pool=None, folds=FOLDS, log=print):
    """與 p3_walkforward 的折迴圈相同 (只算 V3 選擇), run_gates 主呼叫傳入 pool"""
    pool = list(pool) if pool is not None else None
    dates, T, N, C = G["dates"], G["T"], G["N"], G["C"]
    S = np.full((T, N), np.nan); rec, gates = [], {}
    t0 = time.time()
    for nm, cutoff, a, b, role in folds:
        train, ci = G["train_mask"](cutoff); test = (dates >= a) & (dates <= b)
        assert not (train & test).any() and dates[train].max() < pd.Timestamp(a)
        g = G["run_gates"](train, detail=True, pool=pool)
        freq, signc, need, inner_sel, blocks = G["inner_gate5"](train)
        main, how, info = G["pick_main_wf"](g, train, freq, signc, need)
        keep, A, Bs, mstat = G["mom_decision"](main, g, train, blocks)
        final = Bs if keep else A
        sg = g["sign"].copy(); sg[C.MOM_NAME] = 1.0 if np.isnan(sg.get(C.MOM_NAME, np.nan)) else sg[C.MOM_NAME]
        S[test] = G["score_from"](final, sg, g["weight"], test)[test]
        tb = g["table"]
        gates[nm] = dict(pass3b=sorted(tb.index[tb.gate3b_pass.astype(bool)]), gate4=list(g["selected"]),
                         inner_freq={k: int(v) for k, v in freq.items() if v > 0}, need=int(need))
        rec.append(dict(fold=nm, role=role, cutoff=cutoff, test_start=a, test_end=b, train_rows=int(train.sum()),
                        inner_blocks=len(blocks), gate5_need=need, gate4_selected=";".join(g["selected"]),
                        main_rule=";".join(main), mom_keep=bool(keep), mom_stat=json.dumps(mstat), final_factors=";".join(final),
                        weights=";".join(f"{n}:{g['weight'][n]:.4f}" for n in final)))
        log(f"[{nm}] gate4 {len(g['selected'])} | main {main} | final {final} | {time.time() - t0:.0f}s")
    return rec, gates, S
