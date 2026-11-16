# -*- coding: utf-8 -*-
"""讀股票名單：接受 stock_id 或 code 欄位（團隊候選池用的是 code）。"""
import pandas as pd

DEFAULT = "universe/ai_candidates_104.csv"


def load_stock_list(path=DEFAULT):
    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    col = "stock_id" if "stock_id" in df.columns else "code" if "code" in df.columns else None
    if col is None:
        raise SystemExit(f"{path} 需要 stock_id 或 code 欄位，目前欄位：{list(df.columns)}")
    ids = df[col].dropna().str.strip()
    return ids[ids != ""].unique().tolist()


ALIASES = "universe/aliases.csv"


def load_aliases(path=DEFAULT, alias_path=ALIASES):
    """{代號: [(別名, (會包含這個別名的「別檔」別名, ...)), ...]}，給文章判斷「哪段文字在講這檔股票」。

    別名 = 代號 + 名稱 + 去掉 -KY 的名稱 + aliases.csv 的 add_aliases − drop_aliases（多個用 | 分隔）。
    regex_aliases：一格一個正規表示式（要看上下文的名稱，例如 世界 只在標題開頭或後接「營收」時才算），存成 "re:<pattern>"。
    第二個元素是 blockers：例如 南亞(1303) 的「南亞」出現在「南亞科」「南亞電路板」裡時不算提到南亞。
    名單檔不存在時回傳 {}（呼叫端只用代號）。
    """
    from pathlib import Path
    import re
    if not path or not Path(path).exists():
        return {}
    u = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    col = "stock_id" if "stock_id" in u.columns else "code"
    names = u["name"].fillna("") if "name" in u.columns else pd.Series("", index=u.index)
    extra = {}
    if alias_path and Path(alias_path).exists():
        a = pd.read_csv(alias_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
        extra = {r["code"]: r for _, r in a.iterrows()}
    split = lambda s: [x.strip() for x in str(s).split("|") if x.strip()]
    plain = {}
    for sid, name in zip(u[col].str.strip(), names.str.strip()):
        al = {sid, name, re.sub(r"-KY$", "", name)}
        if sid in extra:
            al |= set(split(extra[sid]["add_aliases"]))
            al -= set(split(extra[sid]["drop_aliases"]))
        plain[sid] = sorted(a for a in al if a)
    out = {sid: [(a, tuple(sorted({b for s2, bs in plain.items() if s2 != sid for b in bs if a in b and b != a})))
                 for a in al] for sid, al in plain.items()}
    for sid, r in extra.items():
        pat = str(r.get("regex_aliases", "") or "").strip()
        if pat and sid in out:
            re.compile(pat)                                   # 寫錯就在載入時報錯，不要默默失效
            out[sid].append(("re:" + pat, ()))
    return out


def alias_conflicts(aliases):
    """列出「某檔的別名被別檔別名包含」的情況（已由 blockers 處理，用來人工檢查）。"""
    return [(sid, a, b) for sid, al in aliases.items() for a, bs in al for b in bs if not a.startswith("re:")]
