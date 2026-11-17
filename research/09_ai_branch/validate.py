"""
AI 輸出 → 程式檢查與修正（事先寫死的規則，AI 不能改）：
  引用：逐字摘錄 10–200 字、必須出現在該則新聞的 title + excerpt（AI 實際收到的文字）；同事件層的正規化（NFKC、去空白）
  作廢：±2 沒有合格引用 → 該檔分數改 0；avoid、themes 引用不合格 → 刪除；全部計入 M5
  組合：只留 150 檔；新買進不得是 tradable=N；22–30 檔（不足從四因子排序補 1%、超過取權重最大 30 檔）；
        現金夾在 [2%, 20%]；單檔 ≥ 1%，台積電 ≤ 23.5%、其他 ≤ 9%（引擎的目標上限，留價格漂移緩衝）
"""
from __future__ import annotations
import re, unicodedata
import numpy as np
import common  # noqa: F401  （把 remediation_v1 加進 sys.path）
from src.engine.decide import capped_weights, EngineConfig

CFG = EngineConfig()
N_MIN_TARGET, N_MAX = 22, 30
CASH_MIN, CASH_MAX = 0.02, 0.20
MAX_AVOID, MAX_THEMES, MIN_THEME_CODES, MAX_HORIZON = 10, 5, 3, 20


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s if isinstance(s, str) else ""))


def quote_ok(q: dict, lookup: dict) -> bool:
    src = lookup.get(q.get("id"))
    qt = norm(q.get("quote"))
    return src is not None and 10 <= len(qt) <= 200 and qt in norm(src)


def _judge(quotes, lookup, stats):
    qs = [q for q in (quotes or []) if isinstance(q, dict)]
    res = [quote_ok(q, lookup) for q in qs]
    stats["quotes"] += len(res); stats["quotes_ok"] += sum(res)
    return bool(res) and all(res)


def fix(out: dict, lookup: dict, mt, f4_order: list[str], prev_codes: set) -> dict:
    """out: AI 原始 JSON；mt: market_table；f4_order: 四因子候選排序；prev_codes: 昨日目標持股"""
    codes = list(mt.index)
    tradable = mt["tradable"].to_dict()
    st = dict(quotes=0, quotes_ok=0, void_strong=0, void_avoid=0, void_theme=0)
    fixes = []
    # ---- 分數
    raw = out.get("scores") or {}
    scores = {}
    for c in codes:
        v = raw.get(c, 0)
        scores[c] = int(v) if isinstance(v, (int, float)) and -2 <= v <= 2 else 0
    missing = [c for c in codes if c not in raw]
    if missing:
        fixes.append(f"scores 缺 {len(missing)} 檔 → 0")
    strong = {}
    for s in out.get("strong_calls") or []:
        if isinstance(s, dict) and s.get("code") in scores:
            strong.setdefault(s["code"], []).append(s)
    for c in codes:
        if abs(scores[c]) == 2:
            calls = strong.get(c, [])
            ok = any([_judge(s.get("quotes"), lookup, st) for s in calls])     # list：每筆引用都計入通過率
            if not ok:
                scores[c] = 0; st["void_strong"] += 1
    n_strong = sum(1 for c in codes if abs(raw.get(c, 0) if isinstance(raw.get(c, 0), (int, float)) else 0) == 2)
    # ---- 避開
    avoid = []
    for a in (out.get("avoid") or [])[:MAX_AVOID]:
        if isinstance(a, dict) and a.get("code") in scores and _judge(a.get("quotes"), lookup, st):
            if a["code"] not in avoid:
                avoid.append(a["code"])
        else:
            st["void_avoid"] += 1
    if len(out.get("avoid") or []) > MAX_AVOID:
        fixes.append(f"avoid {len(out['avoid'])} 檔 → 只取前 {MAX_AVOID}")
    # ---- 題材
    themes = []
    for t in (out.get("themes") or [])[:MAX_THEMES]:
        if not isinstance(t, dict):
            st["void_theme"] += 1; continue
        tc = [c for c in dict.fromkeys(t.get("codes") or []) if c in scores]
        h = t.get("horizon_days")
        ok = (t.get("direction") in ("看多", "看空") and len(tc) >= MIN_THEME_CODES and isinstance(h, (int, float))
              and _judge(t.get("quotes"), lookup, st))
        if not ok:
            st["void_theme"] += 1; continue
        hh = int(min(max(int(h), 1), MAX_HORIZON))
        if hh != h:
            fixes.append(f"題材「{t.get('name')}」期限 {h} → {hh}")
        themes.append(dict(name=t.get("name", ""), direction=t["direction"], industry=t.get("industry", ""), codes=tc, horizon_days=hh))
    # ---- 組合
    pf = out.get("portfolio") or {}
    w = {}
    for hld in pf.get("holdings") or []:
        if not isinstance(hld, dict):
            continue
        c, x = hld.get("code"), hld.get("weight")
        if c not in scores or not isinstance(x, (int, float)) or x <= 0:
            fixes.append(f"持股 {c} 權重 {x} 不合格 → 刪除"); continue
        if not tradable.get(c, False) and c not in prev_codes:
            fixes.append(f"{c} 明天不可交易且非既有持股 → 刪除"); continue
        w[c] = w.get(c, 0.0) + float(x)
    w = {c: x for c, x in w.items() if x >= 0.005}
    if len(w) > N_MAX:
        keep = sorted(w, key=lambda c: (-w[c], c))[:N_MAX]
        fixes.append(f"持股 {len(w)} 檔 → 取權重最大 {N_MAX} 檔"); w = {c: w[c] for c in keep}
    if len(w) < N_MIN_TARGET:
        add = [c for c in f4_order if c not in w and tradable.get(c, False)][: N_MIN_TARGET - len(w)]
        fixes.append(f"持股 {len(w)} 檔 → 由四因子排序補 {len(add)} 檔（{', '.join(add)}）")
        for c in add:
            w[c] = 0.01
    cash = pf.get("cash")
    cash = float(cash) if isinstance(cash, (int, float)) else CASH_MIN
    c2 = min(max(cash, CASH_MIN), CASH_MAX)
    if abs(c2 - cash) > 1e-9:
        fixes.append(f"現金 {cash:.3f} → {c2:.3f}")
    sel = sorted(w)
    x = np.array([w[c] for c in sel], float); x = x / x.sum()
    tc = np.array([CFG.tcap_2330 if c == "2330" else CFG.tcap_other for c in sel])
    before = x.copy()
    for _ in range(20):                                       # 同引擎 target_weights：下限 1%、目標上限
        x = np.maximum(x, CFG.min_w); x = capped_weights(x, tc)
        if x.min() >= CFG.min_w - 1e-9:
            break
    if np.abs(x - before).max() > 1e-6:
        fixes.append("權重套用下限 1%／上限（台積電 23.5%、其他 9%）後重新分配")
    weights = {c: round(float(v * (1 - c2)), 8) for c, v in zip(sel, x)}
    return dict(scores=scores, avoid=avoid, themes=themes, weights=weights, cash=c2, fixes=fixes, n_strong_raw=n_strong,
                market_risk=(out.get("market_risk") or {}).get("level"), stats=st)
