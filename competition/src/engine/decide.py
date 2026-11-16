"""
decide(snapshot, state, cfg) -> FrozenOrders
只接收 Snapshot (≤ d 資料) 與有效帳本狀態; 本模組不得匯入 market / settle (AST 測試)。

步驟
 1. 目標權重 (v3 建構, 但穩定排序): 基準 = 可選池受限市值加權; 傾斜 = 基準 × exp(λ z), z = 分數百分位 (同值取平均名次)
    排序鍵 = (−傾斜權重, 股票代號) — 明確代號 tie-break, 不加市值次序 (RM-11)
    分數缺值: 個股缺 → z=0 (中性, 計數入 evidence); 全部缺/覆蓋 < cfg.min_score_coverage → fallback (RM-44):
       有持股 → 不交易 (只做合規修正); 無持股 → λ=0 基準建倉。絕不全現金。
 2. 交易判定 (v3 daily_threshold): 新進/出清/|目標−現權重| > 門檻/超過觸發上限; 現金過多時補低配
 3. 官方公式 (GUIDE ⑥): 目標股數 = floor(w × 前日淨值 ÷ 前日收盤 ÷ 1000) × 1000; 委託 = 目標 − 現有整張部分
    零股殘餘永不下單 (RM-10)。d 停牌、無價格界限者不下單。
 4. 事前預算 (RM-01/03/04):
    cash + Σ_sell q×跌停價×(1−賣費) [扣除最壞 k 筆賣單失敗] − Σ_buy q×漲停價×(1+買費) − reserve×NAV ≥ 0
    不滿足 → 對所有買進的「權重增量」乘 s∈[0,1], 二分搜尋最大可行 s, 用官方公式重算 (宣告的 target_weight 即為縮放後值)
 5. 產出: 排序後委託 + 決策證據 + posture 宣告 (GUIDE ③) + canonical JSON sha256
事件層 (src/events) 只能經由 Overlay 影響委託: 刪買單、照指定整張數賣出、把股票移出目標 (由 F4 下一名補位)。
overlay=None 或全空 → 行為與原 F4 完全相同 (tests/test_engine_overlay.py、test_regression_hashes.py)。
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
import hashlib, json, math
import numpy as np

LOT = 1000


@dataclass(frozen=True)
class EngineConfig:
    lam: float = 1.0
    n: int = 22
    buffer_extra: int = 10
    min_w: float = 0.01
    cash_target: float = 0.02
    tcap_2330: float = 0.235
    tcap_other: float = 0.09
    cap_2330: float = 0.25
    cap_other: float = 0.10
    trig_2330: float = 0.245
    trig_other: float = 0.098
    rebal_threshold: float = 0.02
    cash_topup: float = 0.05
    buy_cost: float = 0.001425
    sell_cost: float = 0.001425 + 0.003
    reserve: float = 0.0                 # 預算保留現金 (占 NAV)
    robust_sell_failures: int = 1        # 工程預設 k=1 (ENGINE_VALIDATION §5-2); 0 = 計入全部賣單所得; k = 扣除最大 k 筆賣單; -1 = 不計任何賣單
    min_score_coverage: float = 0.5      # 可選池中有分數比例 < 此值 → fallback
    n_min: int = 20
    n_max: int = 30


@dataclass(frozen=True)
class Overlay:
    """事件層限制 (由驗證器與持久限制以程式算好後才建立; AI 不產生任何數值)。None 或全空 = 原 F4 行為不變。
    no_add:        不得新增/加碼 (已持有者不因本項被賣)
    exclude:       不可被選入目標 (續抱與新選皆排除); 部位預設出清, 有 force_shares 時依其股數
    force_shares:  ((代號, 今天委託後應持有的整張股數), ...) — 只能少於等於現有整張持股; ≥ 整張持股 = 今天不動"""
    no_add: frozenset = frozenset()
    exclude: frozenset = frozenset()
    force_shares: tuple = ()

    def empty(self):
        return not (self.no_add or self.exclude or self.force_shares)


@dataclass
class LedgerState:
    shares: dict = field(default_factory=dict)   # code -> 股數 (可含零股)
    cash: float = 1_000_000_000.0
    warns: int = 0
    disqualified: bool = False
    dq_date: str | None = None
    over_since: dict = field(default_factory=dict)  # code -> 開始超限的有效交易日序號 (價格造成)
    day_no: int = 0
    pot_dividend: float = 0.0                    # 官方模式: 應收配息 (DataPack receivable_cash), 期末加回
    receivable_shares: dict = field(default_factory=dict)  # 官方模式: 應收配股 (不可賣、不計檔數/權重, 計入 aum)
    nav_tradable: float | None = None            # 賽中: DataPack account.nav_tradable (官方前日淨值; 查無收盤價者以 0 計)

    def copy(self):
        return LedgerState(dict(self.shares), self.cash, self.warns, self.disqualified, self.dq_date,
                           dict(self.over_since), self.day_no, self.pot_dividend, dict(self.receivable_shares), None)


def capped_weights(w, caps):
    w = np.asarray(w, float).copy(); s = w.sum()
    if s <= 0: return w
    w = w / s
    for _ in range(100):
        over = w > caps + 1e-12
        if not over.any(): break
        excess = (w[over] - caps[over]).sum(); w[over] = caps[over]
        free = w < caps - 1e-12
        if not free.any(): break
        w[free] += excess * w[free] / w[free].sum()
    return w


def _avg_rank_pct(x):
    """同值取平均名次的百分位 (與 pandas rank(pct=True) 相同), 與輸入順序無關"""
    order = np.argsort(x, kind="mergesort"); r = np.empty(len(x)); xs = x[order]
    k = 0
    while k < len(x):
        m = k
        while m + 1 < len(x) and xs[m + 1] == xs[k]: m += 1
        r[order[k:m + 1]] = (k + m) / 2 + 1; k = m + 1
    return r / len(x)


def _tilt(snap, cfg: EngineConfig, lam):
    """可選池 U 與傾斜權重 (受限市值權重 × exp(λz)); 排序鍵 (−傾斜, 代號)"""
    codes = np.array(snap.codes)
    U = np.where(snap.eligible & np.isfinite(snap.mcap) & (snap.mcap > 0) & np.isfinite(snap.close))[0]
    if not len(U): return codes, U, np.zeros(0), np.zeros(0, bool), U
    caps = np.where(codes[U] == "2330", cfg.cap_2330, cfg.cap_other)
    base = capped_weights(snap.mcap[U], caps)
    s = snap.score[U]; have = np.isfinite(s)
    z = np.zeros(len(U))
    if have.sum() > 1:
        z[have] = (_avg_rank_pct(s[have]) - 0.5) / 0.2887
    tilt = base * np.exp(lam * z)
    return codes, U, tilt, have, U[np.lexsort((codes[U], -tilt))]   # 主鍵 −tilt, 次鍵 代號 (穩定、可重現)


def candidate_order(snap, cfg: EngineConfig, lam=None):
    """target_weights 實際使用的候選排序 → [代號...]; 事件層的「F4 前 K 名」即此排序"""
    codes, _, _, _, order = _tilt(snap, cfg, cfg.lam if lam is None else lam)
    return [str(codes[j]) for j in order]


def target_weights(snap, held_codes, cfg: EngineConfig, lam=None, n=None, overlay: Overlay | None = None):
    lam = cfg.lam if lam is None else lam
    n = cfg.n if n is None else n
    codes, U, tilt, have, order = _tilt(snap, cfg, lam)
    if len(U) < n + 5: return None, {"reason": "pool_too_small", "pool": int(len(U))}
    rank = {int(j): k for k, j in enumerate(order)}
    blocked = set()
    if overlay is not None:                                  # 排除者不得續抱/新選; 不得新增者只擋新選 (已持有者照常續抱)
        held_set = {int(j) for j in held_codes}
        blocked = {int(j) for j in order if codes[j] in overlay.exclude or (codes[j] in overlay.no_add and int(j) not in held_set)}
    keep = sorted([j for j in held_codes if j in rank and rank[j] < n + cfg.buffer_extra and j not in blocked], key=lambda j: rank[j])[: n]
    sel = keep + [int(j) for j in order if int(j) not in keep and int(j) not in blocked][: n - len(keep)]
    tv = dict(zip(U.tolist(), tilt))
    w = np.array([tv[j] for j in sel]); tc = np.where(codes[sel] == "2330", cfg.tcap_2330, cfg.tcap_other)
    w = w / w.sum()
    for _ in range(20):
        w = np.maximum(w, cfg.min_w); w = capped_weights(w, tc)
        if w.min() >= cfg.min_w - 1e-9: break
    ev = {"pool": int(len(U)), "score_missing_in_pool": int((~have).sum())}
    return dict(zip(sel, w * (1 - cfg.cash_target))), ev


def _official_target_shares(w, nav, close):
    return math.floor(w * nav / close / LOT + 1e-9) * LOT


@dataclass
class FrozenOrders:
    asof: str
    trade_date: str
    orders: list            # [{ticker, side, shares, target_weight, action}]
    decisions: dict         # ticker -> target_weight (含不動者不列)
    evidence: dict
    canonical_json: str = ""
    sha256: str = ""


def _freeze(fo: FrozenOrders):
    body = {"asof": fo.asof, "trade_date": fo.trade_date, "orders": fo.orders}
    fo.canonical_json = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fo.sha256 = hashlib.sha256(fo.canonical_json.encode("utf-8")).hexdigest()
    return fo


def decide(snap, state: LedgerState, cfg: EngineConfig, overlay: Overlay | None = None) -> FrozenOrders:
    if overlay is not None and overlay.empty(): overlay = None
    codes = snap.codes; close = snap.close
    held = {j: q for j, q in ((codes.index(c), q) for c, q in state.shares.items()) if q > 0}
    nav = state.nav_tradable if state.nav_tradable else state.cash + sum(q * close[j] for j, q in held.items())  # 官方「前日淨值」
    odd_only = [j for j, q in held.items() if q < LOT]                    # 只剩零股 (無法合法賣出; 檔數是否計入 = Q6)
    n_eff = max(cfg.n_min, min(cfg.n, cfg.n_max - len(odd_only)))          # 保守: 零股殘餘佔用 30 檔上限
    ev = {"nav_prev": nav, "cash_prev": state.cash, "n_held": len(held), "odd_lot_only": len(odd_only), "n_target": n_eff}
    pool = snap.eligible & np.isfinite(snap.mcap)
    cov = float(np.isfinite(snap.score[pool]).mean()) if pool.any() else 0.0
    ev["score_coverage"] = cov
    if cov < cfg.min_score_coverage:
        if held:
            tw = None; ev["fallback"] = "scores_missing_hold"
        else:
            tw, e2 = target_weights(snap, [], cfg, lam=0.0, n=n_eff, overlay=overlay); ev["fallback"] = "scores_missing_build_lambda0"; ev.update(e2)
    else:
        tw, e2 = target_weights(snap, [j for j in held if j not in odd_only], cfg, n=n_eff, overlay=overlay); ev.update(e2)
    cw = {j: q * close[j] / nav for j, q in held.items()}
    trig = lambda j: cfg.trig_2330 if j == snap.i2330 else cfg.trig_other
    tcap = lambda j: cfg.tcap_2330 if j == snap.i2330 else cfg.tcap_other
    want = {}
    if tw is None:                                     # 不換股; 只對超過觸發上限者減碼到目標上限
        for j, c0 in cw.items():
            if c0 > trig(j): want[j] = tcap(j)
    else:
        for j in (set(cw) | set(tw)) - set(odd_only):
            c0, t0 = cw.get(j, 0.0), tw.get(j, 0.0)
            if (t0 == 0) or (c0 == 0) or abs(t0 - c0) > cfg.rebal_threshold or c0 > trig(j):
                want[j] = t0
    no_buy = set()
    if overlay is not None:                            # 事件層: 受限者不買不加; 指定股數者今天賣到該整張數 (≥ 整張持股 → 不動)
        ix = {c: k for k, c in enumerate(codes)}
        no_buy = {ix[c] for c in overlay.no_add | overlay.exclude | {c for c, _ in overlay.force_shares} if c in ix}
        for j in no_buy:
            if j in want and want[j] > cw.get(j, 0.0): want.pop(j)
        for c, sh in overlay.force_shares:
            j = ix.get(c)
            if j is None or j not in held: continue
            whole = math.floor(held[j] / LOT) * LOT
            sh = max(0, min(int(sh), whole))
            if sh < whole: want[j] = (sh // LOT * LOT + LOT / 2) * close[j] / nav   # 多半張: build() 的 round(8 位)+floor 才不會少 1 張
            else: want.pop(j, None)
        ev["overlay"] = {"no_add": sorted(overlay.no_add), "exclude": sorted(overlay.exclude), "force_shares": dict(overlay.force_shares)}
    if tw is not None and state.cash / nav - sum(want[j] - cw.get(j, 0.0) for j in want) > cfg.cash_topup:
        for j, t0 in tw.items():
            if j not in want and t0 > cw.get(j, 0.0) and j not in no_buy: want[j] = t0
    tradable = lambda j: (not snap.halt[j]) and snap.bounds_from[j] < 2 and np.isfinite(close[j]) and not snap.close_stale[j]

    def build(s):
        """s = 買進權重增量縮放; 回傳 {j: (委託股數, 宣告權重)}"""
        out = {}
        for j, t0 in want.items():
            if not tradable(j): continue
            c0 = cw.get(j, 0.0)
            w = round(float(t0 if t0 <= c0 else c0 + s * (t0 - c0)), 8)     # 宣告值 = 計算值 (官方公式可逐字重算)
            whole = math.floor(held.get(j, 0) / LOT) * LOT                # 零股不參與委託
            tgt = _official_target_shares(w, nav, close[j])
            q = tgt - whole
            if q > 0: q = math.floor(q / LOT) * LOT
            elif q < 0: q = -min(whole, math.ceil(-q / LOT) * LOT)
            if q != 0: out[j] = (q, w)
        return out

    def budget_gap(o):
        sells = sorted([-q * snap.dn[j] * (1 - cfg.sell_cost) for j, (q, _) in o.items() if q < 0], reverse=True)
        k = cfg.robust_sell_failures
        proceeds = 0.0 if k < 0 else sum(sells[k:])
        spend = sum(q * snap.up[j] * (1 + cfg.buy_cost) for j, (q, _) in o.items() if q > 0)
        return state.cash + proceeds - spend - cfg.reserve * nav, proceeds, spend

    o = build(1.0); gap, proc, spend = budget_gap(o); s = 1.0
    if gap < 0:
        lo, hi = 0.0, 1.0
        for _ in range(40):
            mid = (lo + hi) / 2
            if budget_gap(build(mid))[0] >= 0: lo = mid
            else: hi = mid
        s = lo; o = build(s); gap, proc, spend = budget_gap(o)
    ev.update(budget_scale=s, budget_slack=gap, sell_proceeds_lb=proc, buy_spend_ub=spend, budget_feasible=gap >= -1e-6)
    # 預估 (前日收盤) 與 posture (GUIDE ③)
    buy_v = sum(q * close[j] for j, (q, _) in o.items() if q > 0); sell_v = sum(-q * close[j] for j, (q, _) in o.items() if q < 0)
    cash_est = state.cash + sell_v * (1 - cfg.sell_cost) - buy_v * (1 + cfg.buy_cost)
    posture = "increase" if buy_v - sell_v > 0.02 * nav else "reduce" if sell_v - buy_v > 0.02 * nav else "hold"
    if posture == "hold" and abs(buy_v - sell_v) > 0.02 * nav: posture = "increase" if buy_v > sell_v else "reduce"
    after = {j: held.get(j, 0) + o.get(j, (0, 0))[0] for j in set(held) | set(o)}
    n_after = sum(1 for q in after.values() if q > 0)
    new_buys = [j for j, (q, _) in o.items() if q > 0 and held.get(j, 0) == 0]
    ev.update(est_cash_ratio=cash_est / nav, posture=posture, buy_value_prev_close=buy_v, sell_value_prev_close=sell_v,
              n_after_est=n_after, n_after_if_new_buys_fail=n_after - len(new_buys),
              n_after_if_exits_fail=n_after + sum(1 for j, (q, _) in o.items() if q < 0 and after.get(j, 0) <= 0))
    orders = []
    for j in sorted(o, key=lambda j: codes[j]):
        q, w = o[j]
        action = ("BUY" if held.get(j, 0) == 0 else "ADD") if q > 0 else ("SELL_ALL" if after[j] < LOT else "TRIM")
        orders.append({"ticker": codes[j], "side": "BUY" if q > 0 else "SELL", "shares": int(abs(q)),
                       "target_weight": round(float(w), 8), "action": action})
    return _freeze(FrozenOrders(snap.asof, snap.trade_date, orders, {codes[j]: round(float(w), 8) for j, (_, w) in o.items()}, ev))
