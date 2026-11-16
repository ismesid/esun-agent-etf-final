"""T0 逐檔稀疏度盤點：對 nodes.csv 的 T0 彙整主表 edges.csv 與 relations/*/edges.csv，
以相異鄰居節點計，2013–2024 全期加總（不是單一決策日當下，任一天可用的更少）。

口徑
- any_nbr：任何來源任何關係的相異鄰居（open_data、text_peer 是相似度／產業層推估，會把這欄墊高）。
- strict_nbr：relation 為 supplier_of／contract；排除 inferred_supplier，
  並排除 mops_material 帶 low_relevance／集團內／brand_match 旗標的列。
- strict_nonfin_nbr：strict_nbr 再排除年報 contract 細類為 loan（借款／授信）、insurance（保險）的列。
  mops_material 的 contract 沒有細類，無法同樣過濾。
- 鄰居以有 node_id 的另一端計；沒有 node_id 的分成匿名（甲乙丙、A 公司）與具名未解析兩類。

已知限制：匿名正規式會把「甲公司（=艾科索股份有限公司）」這種已附註真名的列、
「臺灣土地銀行…及其他聯貸銀行」判成匿名，也抓不到單字母（B、E、F）；影響約數十列，不改結論。

用法：python -X utf8 scripts/sparsity_per_node.py   → 輸出 稀疏度逐檔表.csv（圖譜資料根目錄）
"""
import glob
import os
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "稀疏度逐檔表.csv"

nodes = pd.read_csv(ROOT / "nodes.csv", dtype=str)
T0 = set(nodes[nodes.graph_tier == "T0"].node_id)
name = dict(zip(nodes.node_id, nodes.name))
tier = dict(zip(nodes.node_id, nodes.graph_tier))

frames = []
m = pd.read_csv(ROOT / "edges.csv", dtype=str)
m["source"] = "main"
m["notes"] = ""
m["src_raw"] = m["src"]
m["dst_raw"] = m["dst"]
frames.append(m[["source", "src", "dst", "src_raw", "dst_raw", "relation", "notes"]])
for f in sorted(glob.glob(str(ROOT / "relations" / "*" / "edges.csv"))):
    e = pd.read_csv(f, dtype=str)
    e["source"] = os.path.basename(os.path.dirname(f))
    if "notes" not in e:
        e["notes"] = ""
    e["notes"] = e["notes"].fillna("")
    frames.append(e[["source", "src", "dst", "src_raw", "dst_raw", "relation", "notes"]])
E = pd.concat(frames, ignore_index=True)
E["sub"] = E.notes.str.extract(r"細類 ([a-z_]+)")[0].fillna("")

print("== relation mix per source ==")
print(E.groupby(["source", "relation"]).size().to_string())

ANON = re.compile(r"^[甲乙丙丁戊己庚辛壬癸][\s公客廠供]|[甲乙丙丁戊己庚辛壬癸]客戶|[甲乙丙丁戊己庚辛壬癸]公司|[甲乙丙丁戊己庚辛壬癸]廠|"
                  r"客戶\s*[A-ZＡ-Ｚ甲乙丙]|[A-Z]\s*客戶|某|供應商\s*[A-Z甲乙丙]|廠商\s*[A-Z甲乙丙]|^[A-Z]\s*公司$|"
                  r"^(Customer|Supplier|Client|Vendor)\s+[A-Z]\b|其他|匿名|未揭露")


def is_anon(s):
    return isinstance(s, str) and bool(ANON.search(s))


FLAGS = ("low_relevance", "集團內", "brand_match")
FINANCIAL_SUB = {"loan", "insurance"}


def is_strict(r):
    if r.relation not in ("supplier_of", "contract"):
        return False
    return not (r.source == "mops_material" and any(k in r.notes for k in FLAGS))


E["strict"] = [is_strict(r) for r in E.itertuples()]
E["strict_nonfin"] = E.strict & ~((E.relation == "contract") & E["sub"].isin(FINANCIAL_SUB))

rows = []  # (t0, neighbor, source, strict, strict_nonfin, relation)
for r in E.itertuples():
    for a, b in ((r.src, r.dst), (r.dst, r.src)):
        if isinstance(a, str) and a in T0 and isinstance(b, str) and b != a:
            rows.append((a, b, r.source, r.strict, r.strict_nonfin, r.relation))
N = pd.DataFrame(rows, columns=["t0", "nbr", "source", "strict", "strict_nonfin", "relation"])

# 另一端沒有 node_id 的邊：匿名或具名未解析
un = []
for r in E.itertuples():
    for a, b, braw in ((r.src, r.dst, r.dst_raw), (r.dst, r.src, r.src_raw)):
        if isinstance(a, str) and a in T0 and not isinstance(b, str):
            un.append((a, braw, r.source, r.relation, is_anon(braw), r.strict))
U = pd.DataFrame(un, columns=["t0", "raw", "source", "relation", "anon", "strict"])
Us = U[U.strict]

d = pd.read_csv(ROOT / "disclosures.csv", dtype=str)
d = d[d.reporter_id.isin(T0)]
d_anon = d[d.is_anonymous == "Y"].groupby("reporter_id").size()
d_named = d[d.is_anonymous != "Y"].groupby("reporter_id").size()


def per_t0(series):
    return pd.Series(sorted(T0)).map(series).fillna(0).astype(int).values


res = pd.DataFrame({"node_id": sorted(T0)})
res["name"] = res.node_id.map(name)
res["any_nbr"] = per_t0(N.groupby("t0").nbr.nunique())
res["strict_nbr"] = per_t0(N[N.strict].groupby("t0").nbr.nunique())
res["strict_nonfin_nbr"] = per_t0(N[N.strict_nonfin].groupby("t0").nbr.nunique())
res["strict_T0_T1_nbr"] = per_t0(N[N.strict & N.nbr.map(tier).isin(["T0", "T1"])].groupby("t0").nbr.nunique())
for s in sorted(E.source.unique()):
    res[f"n_{s}"] = per_t0(N[N.source == s].groupby("t0").nbr.nunique())
res["anon_edges"] = per_t0(U[U.anon].groupby("t0").size())
res["unres_named_edges"] = per_t0(U[~U.anon].groupby("t0").size())
res["disc_anon"] = res.node_id.map(d_anon).fillna(0).astype(int)
res["disc_named"] = res.node_id.map(d_named).fillna(0).astype(int)
res["strict_unres_named"] = per_t0(Us[~Us.anon].groupby("t0").raw.nunique())
res["strict_anon"] = per_t0(Us[Us.anon].groupby("t0").raw.nunique())
res["strict_total_incl_unres"] = res.strict_nbr + res.strict_unres_named
res.to_csv(OUT, index=False, encoding="utf-8-sig")
print(f"\nwrote {OUT} ({len(res)} rows)")

print("\n== T0 nodes touched per source (any edge) ==")
print(N.groupby("source").t0.nunique().to_string())


def bucket(x):
    return "0" if x == 0 else "1" if x == 1 else "2" if x == 2 else "3-5" if x <= 5 else "6-10" if x <= 10 else "11+"


ORDER = ["0", "1", "2", "3-5", "6-10", "11+"]
for col in ("any_nbr", "strict_nbr", "strict_nonfin_nbr", "strict_T0_T1_nbr", "strict_total_incl_unres"):
    print(f"\n== distribution of {col} over {len(res)} T0 ==")
    print(res[col].map(bucket).value_counts().reindex(ORDER).fillna(0).astype(int).to_string())
    print("median", res[col].median(), "mean", round(res[col].mean(), 1))

print("\n== anonymous & unresolved (edges whose other end has no node_id) ==")
print("anon edges total", int(U.anon.sum()), "| unresolved named", int((~U.anon).sum()))
print(U.groupby(["source", "anon"]).size().to_string())
print("T0 with disclosures anon>0:", int((res.disc_anon > 0).sum()), "| anon rows", int(res.disc_anon.sum()),
      "| named rows", int(res.disc_named.sum()))
print("T0 whose disclosures are mostly anonymous (anon>=named and anon>0):",
      int(((res.disc_anon >= res.disc_named) & (res.disc_anon > 0)).sum()))

cols = ["node_id", "name", "strict_nbr", "strict_nonfin_nbr", "strict_unres_named", "strict_anon", "any_nbr",
        "n_main", "n_annual_report", "n_mops_material", "n_overseas", "disc_named", "disc_anon"]
print(f"\n== T0 with strict_nbr<=2 ({int((res.strict_nbr <= 2).sum())}) ==")
print(res[res.strict_nbr <= 2].sort_values(["strict_nbr", "node_id"])[cols].to_string(index=False))
print(f"\n== T0 with strict_nonfin_nbr<=2 ({int((res.strict_nonfin_nbr <= 2).sum())}) but strict_nbr>=3 ==")
print(res[(res.strict_nonfin_nbr <= 2) & (res.strict_nbr >= 3)].sort_values("node_id")[cols].to_string(index=False))
print("\n== T0 with anonymous disclosures (disc_anon>0) ==")
print(res[res.disc_anon > 0].sort_values("disc_anon", ascending=False)[["node_id", "name", "disc_anon", "disc_named", "strict_nbr", "strict_anon"]].to_string(index=False))
