"""期末 v2 的共用接線：本機路徑、2026 鎖、overlay／凍結分數的模擬迴圈。不修改 competition/src/engine。

鎖（PLAN_v2 §1＋修訂一）：依階段 set_stage(dev|val|test) 截斷所有資料（預設 val）；test 需要 unlocked()。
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


STAGE_END = {"dev": pd.Timestamp("2024-12-31"), "val": pd.Timestamp("2025-12-31"), "test": pd.Timestamp("2026-10-13")}
_STAGE = {"name": "val"}


def set_stage(name):
    """dev → 資料截到 2024-12-31；val → 2025-12-31；test → 2026-10-13（需 unlocked()）。"""
    assert name in STAGE_END
    if name == "test":
        assert unlocked(), "test 需要 FREEZE.txt＝目前 HEAD 且研究程式無未提交修改"
    _STAGE["name"] = name


def unlocked() -> bool:
    """FREEZE.txt（不進 git）第一個字＝完整凍結 SHA，必須等於目前 HEAD，且 analysis/final_report 無未提交修改。"""
    f = os.path.join(FR, "FREEZE.txt")
    if not os.path.exists(f):
        return False
    h = open(f, encoding="utf-8").read().split()[0]
    head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", "analysis/final_report"],
                           capture_output=True, text=True).stdout.splitlines()
    dirty = [x for x in dirty if not x.endswith("FREEZE.txt")]
    return len(h) == 40 and h == head and not dirty


def data_end() -> pd.Timestamp:
    return STAGE_END[_STAGE["name"]]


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
    """同步截斷 dates 與每個分數矩陣到 data_end()。"""
    W = pd.read_pickle(os.path.join(REM_OUT, "p3", "wf_scores.pkl"))
    d = pd.to_datetime(W["dates"]); keep = np.asarray(d <= data_end())
    return dict(dates=d[keep], codes=W["codes"], scores={k: np.asarray(v)[keep] for k, v in W["scores"].items()})


def align_scores(W, name, md):
    """wf_scores 的分數矩陣對齊到 md（截斷後的日期）。"""
    S = pd.DataFrame(W["scores"][name], index=pd.to_datetime(W["dates"]), columns=list(W["codes"]))
    return S.reindex(index=md.dates, columns=md.codes).to_numpy(float)


def load_predictors(cols, years=None):
    end = data_end()
    years = [y for y in (years or range(2018, end.year + 1)) if y <= end.year]   # 不開超出允許年份的檔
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


def simulate(md, scores, start, end, cfg, *, overlay_fn=None, freeze_scores=False, start_cash=1_000_000_000.0,
             dividend_mode="official", stop_on_dq=True):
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
        st, rec = settle(st, fo, md, i1, fill_policy="no_vwap_no_fill", dividend_mode=dividend_mode,
                         universe_mask=md.member[i1], cap_2330=cfg.cap_2330, cap_other=cfg.cap_other,
                         buy_cost=cfg.buy_cost, sell_cost=cfg.sell_cost, n_min=cfg.n_min, n_max=cfg.n_max,
                         diagnostic_after_dq=not stop_on_dq)
        rec.update(post_dq=was_dq, budget_scale=fo.evidence.get("budget_scale"), fallback=fo.evidence.get("fallback", ""),
                   held=";".join(sorted(c for c, q in st.shares.items() if q > 0)))
        rows.append(rec)
        if st.disqualified and stop_on_dq and not was_dq:
            break
    out = pd.DataFrame(rows).set_index("date")
    out.index = pd.to_datetime(out.index)
    base = out.nav_plus_pot if dividend_mode == "official" else out.nav
    out["ret"] = base.pct_change().fillna(base.iloc[0] / start_cash - 1)
    return out, st


CFG_P5 = dict(lam=1.0, n=22, robust_sell_failures=1)


def cfg(**kw):
    return EngineConfig(**{**CFG_P5, **kw})
