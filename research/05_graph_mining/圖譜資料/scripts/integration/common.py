"""整合層共用：路徑、名稱正規化、讀各來源的邊、判斷「有股價」。

整合層讀 `nodes.csv`、`relations/*/edges.csv`、`ref/`，只寫 `integration/`；不改任何來源與受保護檔案。
"""
from __future__ import annotations

import glob
import os
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]  # TZZ/圖譜資料
OUT = ROOT / os.environ.get("INTEGRATION_DIR", "integration")  # v2 rebuild: INTEGRATION_DIR=integration_v2 keeps v1 files untouched
SOURCES = ["annual_report", "group", "mops_material", "open_data", "overseas", "text_peer"]
# 這三個來源的具名端點才建新節點；group 的 owns 另一端是持股法人／個人（見 integration/README.md §3）
NAME_SOURCES = ["annual_report", "mops_material", "overseas"]


def read(path: Path | str, **kw) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig", **kw)


LEGAL = {"inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "llc", "plc", "sarl", "pte", "gmbh", "ag",
         "sa", "nv", "bv", "kk", "sdn", "bhd", "lp", "pty", "oy", "ab", "spa", "srl"}


def norm(s: str) -> str:
    """名稱正規化：大小寫、空白與標點、結尾的公司型態字詞。只用於「同一寫法的變體」併成同一實體，不做翻譯對應。
    公司型態以整個字詞比對（Zinc 不會被截成 z）。"""
    s = str(s).casefold().replace("(股)", "股份有限").replace("（股）", "股份有限")
    s = re.sub(r"(?<=\w)\.(?=\w)", "", s)  # N.V.、S.A.、K.K 先收成 nv、sa、kk，才認得是公司型態
    s = re.sub(r"[\.,，。()（）'’&/]", " ", s)
    toks = [t for t in s.split() if t]
    while toks and toks[-1] in LEGAL:
        toks.pop()
    # 不截株式會社：「佳能株式會社」（日本）截完會等於台灣的「佳能」而被誤對
    s = re.sub(r"(股份有限公司|有限公司|公司|台灣分公司|分公司)+$", "", "".join(toks))
    return re.sub(r"[\s\-_]", "", s)


def load_relation_edges() -> pd.DataFrame:
    """六個來源的邊串成一張，加 source 欄；欄位沿用 relations/README.md。"""
    frames = []
    for s in SOURCES:
        e = read(ROOT / "relations" / s / "edges.csv")
        e["source"] = s
        frames.append(e)
    return pd.concat(frames, ignore_index=True)


def load_main_edges() -> pd.DataFrame:
    """主表 edges.csv（資料格式.md 的欄位）轉成 relations 的欄位，來源記為 main。"""
    m = read(ROOT / "edges.csv")
    w_sales = m["share_of_supplier_sales"] != ""
    out = pd.DataFrame({
        "rel_id": "main_" + m.edge_id,
        "src": m.src, "dst": m.dst, "src_raw": m.src, "dst_raw": m.dst,
        "relation": m.relation, "directed": "Y",
        "weight": m.share_of_supplier_sales.where(w_sales, m.share_of_buyer_purchases),
        "weight_type": ["share_of_supplier_sales" if a else ("share_of_buyer_purchases" if b else "")
                        for a, b in zip(w_sales, m.share_of_buyer_purchases != "")],
        "confidence": m.evidence_level, "period": "FY" + m.report_year,
        "valid_from": m.valid_from, "valid_to": m.valid_to,
        "source_type": "other", "extracted_by": "rule", "verified": "none",
        "notes": "主表 edges.csv；kind=" + m.kind + "；status=" + m.status,
    })
    out["source"] = "main"
    return out


MODES = ["id", "eq", "eq+parent"]


def neighbor_pairs(A: pd.DataFrame, mode: str, t0: set[str]) -> pd.DataFrame:
    """edges_all 兩端都有 id 的邊，展開成兩個方向的 (t0, 鄰居, 鄰居的替身 alt1／alt2, 有效區間, 族群標籤)。
    mode：id 原 id；eq 併入等價代號（改制換代號、改名）；eq+parent 再加子公司→上市母公司候選的替身（上界）。"""
    out = []
    for a, b in (("src", "dst"), ("dst", "src")):
        d = pd.DataFrame({"t0": A[a], "nbr": A[b], "alt1": "", "alt2": "", "vf": A.valid_from, "vt": A.valid_to, "fam": A.fam_tags})
        if mode != "id":
            d["t0"] = A[a + "_eq"].where(A[a + "_eq"] != "", A[a])
            d["nbr"] = A[b + "_eq"].where(A[b + "_eq"] != "", A[b])
            d["alt1"] = A[b]  # 原 id（舊代號）也要查有沒有股價
        if mode == "eq+parent":
            d["alt2"] = A[b + "_parent"]
        out.append(d)
    P = pd.concat(out, ignore_index=True)
    return P[P.t0.isin(t0) & (P.t0 != P.nbr)]


def active_priced(P: pd.DataFrame, year: int, pr: "Priced") -> tuple[pd.DataFrame, pd.Series]:
    """該年 7/1 當日有效的列，以及各列的鄰居（或其替身）當年有沒有股價。"""
    t = f"{year}-07-01"
    act = P[(P.vf < t) & ((P.vt == "") | (P.vt >= t))]
    priced = pr.by_year[year] | pr.other
    return act, act.nbr.isin(priced) | act.alt1.isin(priced) | act.alt2.isin(priced)


class Priced:
    """某節點在某年（當年 6 月底）有沒有股價。規則同 scripts/relations/group_40_report.py：
    台股看 market_cap_monthly.parquet 當年 6 月有市值；其餘看 ref/node_sources.csv 的 price_source 不是 none。
    2025 年起 parquet 不再更新，整合層只算到 2024。"""

    def __init__(self) -> None:
        cap = pd.read_parquet(ROOT / "raw" / "nodedata" / "market" / "market_cap_monthly.parquet")
        src = read(ROOT / "ref" / "node_sources.csv")
        self.other = set(src.loc[(src.price_source != "none") & ~src.node_id.str.fullmatch(r"\d{4}"), "node_id"])
        self.by_year: dict[int, set[str]] = {}
        for y in range(2013, 2025):
            row = cap[(cap.index.year == y) & (cap.index.month == 6)]
            self.by_year[y] = set(row.columns[row.notna().any(axis=0).values])

    def __call__(self, node: str, year: int) -> bool:
        return node in self.other or node in self.by_year[year]
