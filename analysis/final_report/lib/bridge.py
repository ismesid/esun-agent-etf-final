"""期末 v2 的共用接線：本機路徑、2026 鎖、overlay／凍結分數的模擬迴圈。不修改 competition/src/engine。

鎖（PLAN_v2 §1）：預設所有資料截到 LOCK_END=2025-12-31；只有 analysis/final_report/FREEZE.txt 存在且
內容（第一行）等於 git 中該檔記載的凍結 commit 雜湊、且該 commit 存在時，才放行到 2026-10-14。
"""
from __future__ import annotations
import os, sys, subprocess
import numpy as np, pandas as pd

FR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))            # analysis/final_report
ROOT = os.path.abspath(os.path.join(FR, "..", ".."))
COMP = os.path.join(ROOT, "competition")
REM = os.path.join(ROOT, "data", "competition_live", "esun-agent-fund_since20261015_20261117", "repo_資料探勘", "remediation_v1")
REM_OUT = os.path.join(REM, "outputs")
HANDOFF = os.path.join(REM_OUT, "p3", "handoff")
UNIV = os.path.join(ROOT, "research", "01_factor_screening", "funnel")
PANEL = os.path.join(ROOT, "data", "tej", "panel.pkl")
OUT = os.path.join(ROOT, "data", "derived", "final_report")
os.makedirs(OUT, exist_ok=True)

DEV = ("2018-08-01", "2024-12-31")
VAL = ("2025-01-01", "2025-12-31")
TEST = ("2026-01-02", "2026-10-13")
LOCK_END = pd.Timestamp("2025-12-31")
DATA_END = pd.Timestamp("2026-10-14")

sys.path.insert(0, COMP)
import src.engine.data as _ed                                                  # noqa: E402
from src.engine.decide import decide, LedgerState, EngineConfig, Overlay       # noqa: E402,F401
from src.engine.snapshot import build_asof_snapshot                            # noqa: E402
from src.engine.settle import settle                                           # noqa: E402


def unlocked() -> bool:
    f = os.path.join(FR, "FREEZE.txt")
    if not os.path.exists(f):
        return False
    h = open(f, encoding="utf-8").read().split()[0]
    r = subprocess.run(["git", "-C", ROOT, "cat-file", "-t", h], capture_output=True, text=True)
    return r.stdout.strip() == "commit"


def data_end() -> pd.Timestamp:
    return DATA_END if unlocked() else LOCK_END


def load_panel():
    P = pd.read_pickle(PANEL)
    end = data_end()
    return {k: (v.loc[:end] if hasattr(v, "loc") else v) for k, v in P.items()}


# 改接本機路徑（只改 module 變數，不改檔案）
_ed.UNIV = UNIV
_ed.RV = REM
_ed.load_panel = load_panel


def load_market(universe="pit"):
    P = load_panel()
    return _ed.load_market(universe, "cash", P=P)


def load_wf_scores():
    W = pd.read_pickle(os.path.join(REM_OUT, "p3", "wf_scores.pkl"))
    return W


def align_scores(W, name, md):
    """wf_scores 的分數矩陣對齊到 md（截斷後的日期）。"""
    S = pd.DataFrame(W["scores"][name], index=pd.to_datetime(W["dates"]), columns=list(W["codes"]))
    return S.reindex(index=md.dates, columns=md.codes).to_numpy(float)


def load_predictors(cols, years=None):
    end = data_end()
    years = years or range(2018, end.year + 1)
    parts = []
    for y in years:
        x = pd.read_parquet(os.path.join(HANDOFF, f"predictors_{y}.parquet"), columns=["date", "code"] + list(cols))
        x["date"] = pd.to_datetime(x["date"])
        parts.append(x[x.date <= end])
    return pd.concat(parts, ignore_index=True)


def seasons(md, first_decision, last_end, step=24):
    """不重疊賽季：決策日索引每次 +step；回傳 (決策日, 最後估值日)。"""
    td = md.dates[md.dates >= pd.Timestamp(first_decision)]
    out = []
    for s in range(0, len(td), step):
        if s + 24 >= len(td) or td[s + 24] > pd.Timestamp(last_end):
            break
        out.append((td[s], td[s + 24]))
    return out


def simulate(md, scores, start, end, cfg, *, overlay_fn=None, freeze_scores=False, start_cash=1_000_000_000.0):
    """同 competition/src/engine/run.simulate（official 股利、stop_on_dq=True），另加：
    overlay_fn(i) -> Overlay | None：第 i 日（決策日）的 overlay。
    freeze_scores：分數固定為第一個決策日那一列。"""
    days = np.where((md.dates >= pd.Timestamp(start)) & (md.dates <= pd.Timestamp(end)))[0]
    st = LedgerState(cash=float(start_cash))
    S = scores
    if freeze_scores:
        S = np.array(scores, copy=True)
        S[days[0]:] = scores[days[0]]
    rows = []
    for i in days[:-1]:
        i1 = i + 1
        snap = build_asof_snapshot(md, i, S, trade_date=str(md.dates[i1].date()))
        ov = overlay_fn(i) if overlay_fn else None
        fo = decide(snap, st, cfg, overlay=ov)
        was_dq = st.disqualified
        st, rec = settle(st, fo, md, i1, fill_policy="no_vwap_no_fill", dividend_mode="official",
                         universe_mask=md.member[i1], cap_2330=cfg.cap_2330, cap_other=cfg.cap_other,
                         buy_cost=cfg.buy_cost, sell_cost=cfg.sell_cost, n_min=cfg.n_min, n_max=cfg.n_max,
                         diagnostic_after_dq=False)
        rec.update(post_dq=was_dq, budget_scale=fo.evidence.get("budget_scale"), fallback=fo.evidence.get("fallback", ""))
        rows.append(rec)
        if st.disqualified and not was_dq:
            break
    out = pd.DataFrame(rows).set_index("date")
    out.index = pd.to_datetime(out.index)
    base = out.nav_plus_pot
    out["ret"] = base.pct_change().fillna(base.iloc[0] / start_cash - 1)
    return out, st


CFG_P5 = dict(lam=1.0, n=22, robust_sell_failures=1)


def cfg(**kw):
    return EngineConfig(**{**CFG_P5, **kw})
