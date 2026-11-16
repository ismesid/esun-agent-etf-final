"""整合步驟 4：邊權重表。不碰報酬，只整理各來源本來就有的權重，單位統一，並報告覆蓋。

輸出 integration/edge_weights.csv，每個「有權重資料」的邊一列（沒有任何權重的邊不在表內，等權）：
- w_norm   換成 0–1 的強度：占比（%→小數）、持股比例（%→小數）、相似度（cosine）、產業關聯係數（io_coef）。
           合約金額沒有 0–1 的意義（單筆合約，不是關係占比），w_norm 留空，金額放在 amount_twd。
- cust_share_of_supplier_sales  供應商銷貨中這個客戶的占比（dst 對 src 的重要性）；supplier_of 才有
- supp_share_of_buyer_purchases 客戶進貨中這個供應商的占比（src 對 dst 的重要性）；supplier_of 才有
- w_basis  一句話：這個數字是什麼

權重在特徵裡怎麼用見 圖譜特徵/graphfeat/weighted.py。這裡不估計任何權重：沒有可信的占比資料就不編造，
也沒有用報酬調過任何東西（建邊計畫 §5：用報酬估權重要先登記，且檢定力不足時預設等權）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, ROOT, read  # noqa: E402

UNIT = {"share_of_supplier_sales": 100.0, "share_of_buyer_purchases": 100.0, "ownership_pct": 100.0, "cosine": 1.0, "io_coef": 1.0}
BASIS = {"share_of_supplier_sales": "客戶占供應商銷貨比（來源：年報前十大客戶表、10-K 客戶集中度）",
         "share_of_buyer_purchases": "供應商占客戶進貨比（來源：年報主要供應商表）",
         "amount_twd": "單筆合約金額（新台幣元），不是關係占比",
         "ownership_pct": "持股比例", "cosine": "文字或專利相似度（統計推估，非揭露）", "io_coef": "產業關聯表係數（產業層推估）"}


def main() -> None:
    E = read(OUT / "edges_all.csv")
    E = E[E.weight != ""].copy()
    E["w_raw"] = pd.to_numeric(E.weight, errors="coerce")
    assert E.w_raw.notna().all(), "weight 有無法轉成數字的值"
    E["w_norm"] = [r / UNIT[t] if t in UNIT else np.nan for r, t in zip(E.w_raw, E.weight_type)]
    bad = E[(E.w_norm.notna()) & ((E.w_norm < 0) | (E.w_norm > 1.0 + 1e-9))]
    assert bad.empty, f"w_norm 超出 0–1：{len(bad)} 列，例 {bad[['source', 'rel_id', 'weight_type', 'weight']].head(3).values.tolist()}"
    E["amount_twd"] = [r if t == "amount_twd" else np.nan for r, t in zip(E.w_raw, E.weight_type)]
    sup = E.relation == "supplier_of"
    E["cust_share_of_supplier_sales"] = np.where(sup & (E.weight_type == "share_of_supplier_sales"), E.w_norm, np.nan)
    E["supp_share_of_buyer_purchases"] = np.where(sup & (E.weight_type == "share_of_buyer_purchases"), E.w_norm, np.nan)
    E["w_basis"] = E.weight_type.map(BASIS)
    cols = ["source", "rel_id", "relation", "family", "src", "dst", "valid_from", "valid_to", "weight_type", "w_norm", "amount_twd",
            "cust_share_of_supplier_sales", "supp_share_of_buyer_purchases", "w_basis"]
    E[cols].to_csv(OUT / "edge_weights.csv", index=False, encoding="utf-8-sig")

    # ---- 覆蓋報告 ----
    all_e = read(OUT / "edges_all.csv")
    nodes = read(ROOT / "nodes.csv")
    t0 = set(nodes[nodes.graph_tier == "T0"].node_id)
    print(f"edge_weights.csv：{len(E)} 列（edges_all 共 {len(all_e)} 列）")
    tot = all_e.groupby("relation").size().rename("edges")
    has = E.groupby("relation").size().rename("with_weight")
    cov = pd.concat([tot, has], axis=1).fillna(0).astype(int)
    cov["share"] = (cov.with_weight / cov.edges).round(3)
    print(cov.to_string())

    s = all_e[(all_e.relation == "supplier_of") & (all_e.src != "") & (all_e.dst != "") & (all_e.in_default == "Y")]
    sw = E[(E.relation == "supplier_of")]
    key = lambda d: set(zip(d.source, d.rel_id))  # noqa: E731
    shared = key(s) & key(sw[sw.w_norm.notna()])
    print(f"\n建議子集的 supplier_of 有 id 的邊 {len(s)} 條；其中有占比（0–1）的 {len(shared)} 條（{len(shared) / len(s):.1%}）；"
          f"有合約金額的 {len(key(s) & key(sw[sw.amount_twd.notna()]))} 條（金額不是占比）")
    for who, col in (("src", "cust_share_of_supplier_sales"), ("dst", "supp_share_of_buyer_purchases")):
        w = sw[sw[col].notna()]
        w = w[w[who].isin(t0)]
        print(f"  {col}：以 T0 為 {'供應商' if who == 'src' else '客戶'} 的邊 {len(w)} 條，涉及 T0 {w[who].nunique()} 檔；占比中位數 {w[col].median():.3f}，"
              f"P90 {w[col].quantile(.9):.3f}，最大 {w[col].max():.3f}")
    for fam in ("owns", "io_link", "tech_peer", "text_peer"):
        x = all_e[(all_e.family == fam) & (all_e.in_default == "Y")]
        xw = E[(E.family == fam)]
        n_all = int((all_e.family == fam).sum())
        print(f"  {fam}：建議子集 {len(x)} 條；全部 {n_all} 條中有權重 {len(xw)} 條" + (f"（{n_all - len(xw)} 條沒有持股比例）" if fam == "owns" else ""))


if __name__ == "__main__":
    main()
