"""Sanity checks and coverage report for relations/text_peer/edges.csv (no returns, no IC).

Output: relations/text_peer/coverage.csv   one row per T0 firm: supply-chain edges?, text-peer
                                            neighbours per calendar year, first date with a neighbour
        relations/text_peer/checks.md      numbers quoted in the README (re-generated on every run)

Checks
  1. Coverage: per calendar year, T0 firms with >= 1 text_peer neighbour on at least one day / on the
     reference date; the T0 firms with no edge at all in edges.csv (supply chain) and how many of them
     text_peer reaches.
  2. Fiscal-year tables (raw/text_peer/sim/FY20xx_matrix.csv, top-5 per firm): hit rate on a list of
     well-known peer pairs, share of top-5 neighbours in the same official industry (TWSE/TPEx 產業別)
     and the same nodes.csv layer vs. the all-pairs base rate, top-5 overlap between consecutive years.
  3. Top-5 of 20 firms at a reference date (as the edges say), for manual review.
  4. Cross-sector pairs among the edges, with the n-grams that contribute most to their cosine.
Run: python -u text_peer_check.py
"""
import csv
import itertools
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

import text_peer_build as B

ROOT = B.ROOT
OUT = B.OUTDIR
REF_DATES = ["2023-12-31", "2024-12-31", "2025-12-31", "2026-10-16"]
YEARS = [2023, 2024, 2025, 2026]
REVIEW = ["2882", "2881", "2884", "5876", "2603", "2609", "2618", "2412", "3045", "2912", "1216",
          "2408", "2344", "3324", "3017", "2330", "2002", "6446", "3293", "2207"]
KNOWN = [("2882", "2881"), ("2891", "2884"), ("2880", "2892"), ("5880", "2892"), ("2801", "2834"),
         ("2886", "2880"), ("2603", "2609"), ("2603", "2615"), ("2609", "2615"), ("2618", "2610"),
         ("2412", "3045"), ("3045", "4904"), ("2912", "5903"), ("2408", "2344"), ("2337", "2344"),
         ("8299", "3260"), ("2451", "3260"), ("2330", "2303"), ("2303", "5347"), ("6770", "5347"),
         ("6488", "6182"), ("5483", "6488"), ("3324", "3017"), ("2382", "3231"), ("2356", "3231"),
         ("2324", "4938"), ("2357", "2376"), ("2377", "2376"), ("2409", "3481"), ("2383", "6274"),
         ("3037", "8046"), ("8046", "3189"), ("2368", "3044"), ("2449", "3264"), ("3711", "6239"),
         ("6223", "6510"), ("6515", "6510"), ("3443", "3661"), ("2002", "8415"), ("1301", "1326"),
         ("1303", "1301"), ("3036", "3702"), ("3211", "6121"), ("4979", "3081"), ("3163", "3363"),
         ("2404", "6139"), ("6139", "5536")]
TELECOM = {"2412", "3045", "4904"}


def industry():
    out = {}
    for fn, key, field in [("TWSE_t187ap03_L.json", "公司代號", "產業別"),
                           ("TPEx_mopsfin_t187ap03_O.json", "SecuritiesCompanyCode", "SecuritiesIndustryCode")]:
        for r in json.load(open(ROOT / "raw" / "ref_src" / fn, encoding="utf-8")):
            out[r[key]] = r[field]
    return out


def sector(code, ind):
    """Broad sector used only to flag suspicious pairs."""
    i = ind.get(code, "")
    if code in TELECOM:
        return "電信"
    for name, codes in [("金融", {"17", "20"}), ("航運", {"15"}), ("民生消費", {"02", "18", "38", "12", "32", "36"}),
                        ("原物料", {"01", "03", "04", "06", "08", "10", "21", "23"}), ("生技", {"22"}),
                        ("電機", {"05"})]:
        if i in codes:
            return name
    return "電子"


def active(e, d):
    return e[(e.valid_from < d) & ((e.valid_to == "") | (e.valid_to >= d))]


def topk(M, k=5):
    S = M.values.copy()
    np.fill_diagonal(S, -9)
    S = np.nan_to_num(S, nan=-9)
    return {c: [M.columns[j] for j in np.argsort(-S[i])[:k]] for i, c in enumerate(M.index)}


def main():
    names, nodes = B.load_names()
    t0 = sorted(names)
    nm = {c: nodes[c]["name"] for c in nodes}
    ind = industry()
    layer = {c: re.sub(r"（.*?）", "", nodes[c]["layer"]).strip() for c in t0 if nodes[c]["layer"]}
    e = pd.read_csv(OUT / "edges.csv", dtype=str, keep_default_na=False)
    sup = pd.read_csv(ROOT / "edges.csv", dtype=str, keep_default_na=False)
    in_sup = set(sup.src) | set(sup.dst)
    zero = [c for c in t0 if c not in in_sup]
    md = []

    # 0. format and point-in-time ------------------------------------------------------------------
    log = {(r["fy"], r["code"]): r for r in B.read_csv(B.RAW / "extract_log.csv")}
    listed = B.listing_dates(t0)
    required = ["rel_id", "src_raw", "dst_raw", "relation", "directed", "confidence", "period", "valid_from",
                "source_type", "source_ref", "extracted_by", "verified"]
    problems = []
    if list(e.columns) != B.FIELDS:
        problems.append("columns differ from relations/README.md")
    if e.rel_id.duplicated().any():
        problems.append("duplicate rel_id")
    for col in required:
        if (e[col] == "").any():
            problems.append(f"empty {col}")
    if not (e.src < e.dst).all():
        problems.append("src >= dst")
    if not ((e.valid_to == "") | (e.valid_to > e.valid_from)).all():
        problems.append("valid_to <= valid_from")
    for r in e.itertuples():
        fa, fb = re.search(r"texts=(FY\d+)/(FY\d+)", r.notes).groups()
        if max(log[(fa, r.src)]["announce_date"], log[(fb, r.dst)]["announce_date"]) > r.valid_from:
            problems.append(f"{r.rel_id} valid_from before a report upload")
        if max(listed[r.src], listed[r.dst]) > r.valid_from:
            problems.append(f"{r.rel_id} valid_from before listing")
    for (a, b), g in e.groupby(["src", "dst"]):
        g = g.sort_values("valid_from")
        ends = g.valid_to.replace("", "9999-12-31").tolist()
        if any(ends[i] > g.valid_from.iloc[i + 1] for i in range(len(g) - 1)):
            problems.append(f"overlapping rows {a}-{b}")
    md.append("## 格式與時點檢查\n")
    md.append(f"{len(e)} 列、{len(e.drop_duplicates(['src', 'dst']))} 個不同配對、時段 {e.valid_from.min()} ～ "
              f"{e.valid_from.max()}（最新一批 {(e.valid_to == '').sum()} 列 valid_to 空白）。"
              "欄位、rel_id 唯一、src<dst、valid_from 不早於兩份年報上傳日與兩家掛牌日、同一配對時段不重疊："
              + ("全部通過。" if not problems else "**問題**：" + "；".join(problems[:20])) + "\n")

    # 1. coverage -------------------------------------------------------------------------------
    cov = []
    for c in t0:
        ec = e[(e.src == c) | (e.dst == c)]
        row = dict(code=c, name=nm[c], supply_chain_edges="Y" if c in in_sup else "N",
                   first_text_peer=ec.valid_from.min() if len(ec) else "")
        for y in YEARS:
            lo, hi = f"{y}-01-01", f"{y}-12-31"
            ey = ec[(ec.valid_from < hi) & ((ec.valid_to == "") | (ec.valid_to >= lo))]
            row[f"n_neighbours_{y}"] = len(set(ey.src) | set(ey.dst) - {c}) if len(ey) else 0
        for d in REF_DATES:
            a = active(ec, d)
            row[f"active_{d}"] = len((set(a.src) | set(a.dst)) - {c})
        cov.append(row)
    cov = pd.DataFrame(cov)
    cov.to_csv(OUT / "coverage.csv", index=False, encoding="utf-8")
    md.append("## 覆蓋（150 檔）\n")
    md.append("| 年 | 該年任一天有 ≥1 個 text_peer 鄰居 | 參考日 | 參考日當天有鄰居 | 參考日鄰居數中位數 |")
    md.append("|---|---|---|---|---|")
    for y, d in zip(YEARS, REF_DATES):
        a = cov[f"active_{d}"]
        md.append(f"| {y} | {(cov[f'n_neighbours_{y}'] > 0).sum()} | {d} | {(a > 0).sum()} | {a[a > 0].median():.0f} |")
    zc = cov[cov.code.isin(zero)]
    md.append(f"\nedges.csv（供應鏈）零邊的 T0：{len(zero)} 檔；其中有 text_peer 鄰居（任一時點）："
              f"{(zc.first_text_peer != '').sum()} 檔；各年：" +
              "、".join(f"{y} {(zc[f'n_neighbours_{y}'] > 0).sum()}" for y in YEARS) + "。")
    still = zc[zc.first_text_peer == ""]
    md.append("仍為零：" + ("、".join(f"{r.code} {r.name}" for r in still.itertuples()) or "無") + "。")
    late = zc[(zc.first_text_peer != "") & (zc.first_text_peer > "2023-12-31")]
    md.append("2024 年以後才有：" + ("、".join(f"{r.code} {r.name}（{r.first_text_peer}）" for r in late.itertuples()) or "無") + "。\n")

    # 2. fiscal-year tables ------------------------------------------------------------------------
    md.append("## 年度表（每家 top-5，全年度語料）\n")
    md.append("| 年度 | 家數 | 已知同業配對命中 | top-5 同官方產業 | 隨機配對同產業 | top-5 同 layer | 隨機同 layer | 與前一年 top-5 重疊 |")
    md.append("|---|---|---|---|---|---|---|---|")
    tables, prev = {}, None
    for f in sorted((B.SIM).glob("FY20*_matrix.csv")):
        fy = f.name[:6]
        M = pd.read_csv(f, index_col=0, dtype={0: str})
        M.index = M.index.astype(str)
        M.columns = M.columns.astype(str)
        nb = topk(M)
        tables[fy] = (M, nb)
        codes = list(M.index)
        pairs = {tuple(sorted((a, b))) for a in nb for b in nb[a]}
        kn = [p for p in KNOWN if p[0] in nb and p[1] in nb]
        hit = sum(tuple(sorted(p)) in pairs for p in kn)
        si = np.mean([ind.get(a) == ind.get(b) for a in nb for b in nb[a]])
        bi = np.mean([ind.get(a) == ind.get(b) for a, b in itertools.combinations(codes, 2)])
        lp = [(a, b) for a in nb for b in nb[a] if a in layer and b in layer]
        sl = np.mean([layer[a] == layer[b] for a, b in lp])
        lc = [c for c in codes if c in layer]
        bl = np.mean([layer[a] == layer[b] for a, b in itertools.combinations(lc, 2)])
        ov = ""
        if prev:
            pnb = tables[prev][1]
            com = set(pnb) & set(nb)
            ov = f"{np.mean([len(set(pnb[c]) & set(nb[c])) / 5 for c in com]):.2f}"
        md.append(f"| {fy} | {len(codes)} | {hit}/{len(kn)} | {si:.2f} | {bi:.2f} | {sl:.2f} | {bl:.2f} | {ov} |")
        prev = fy
    m22, m25 = tables["FY2022"][1], tables["FY2025"][1]
    com = set(m22) & set(m25)
    md.append(f"\nFY2022 對 FY2025 top-5 重疊：{np.mean([len(set(m22[c]) & set(m25[c])) / 5 for c in com]):.2f}。\n")

    # 3. top-5 of 20 firms at the last reference date (from the edges) -----------------------------
    d = REF_DATES[-1]
    snap = pd.read_parquet(B.SIM / "snapshots.parquet")
    last = snap.snapshot[snap.snapshot < d].max()
    s = snap[snap.snapshot == last]
    md.append(f"## 20 檔的 top-5（快照 {last}，邊表在 {d} 生效的版本）\n")
    md.append("| 公司 | 產業 | top-5（cosine） |")
    md.append("|---|---|---|")
    for c in REVIEW:
        sc = pd.concat([s[s.a == c].rename(columns={"b": "o", "rank_ab": "r"})[["o", "cos", "r"]],
                        s[s.b == c].rename(columns={"a": "o", "rank_ba": "r"})[["o", "cos", "r"]]])
        sc = sc.sort_values("r").head(5)
        md.append(f"| {c} {nm[c]} | {ind.get(c)} | " + "、".join(f"{o} {nm[o]} {v:.2f}" for o, v in zip(sc.o, sc.cos)) + " |")

    # 4. cross-sector pairs -------------------------------------------------------------------------
    pairs = e.drop_duplicates(["src", "dst"]).copy()
    pairs["sa"] = pairs.src.map(lambda c: sector(c, ind))
    pairs["sb"] = pairs.dst.map(lambda c: sector(c, ind))
    cross = pairs[pairs.sa != pairs.sb]
    md.append(f"\n## 跨大類配對（可疑）\n\n不同配對共 {len(pairs)} 個，其中大類不同 {len(cross)} 個"
              f"（{len(cross) / len(pairs):.0%}）。依大類組合：" +
              "、".join(f"{a}–{b} {n}" for (a, b), n in Counter(tuple(sorted(x)) for x in zip(cross.sa, cross.sb)).most_common(12)) + "。\n")
    # contributing n-grams on the FY2024 table
    fy = "FY2024"
    keys = sorted(k for k in [(fy, c) for c in tables[fy][0].index])
    toks = {k: B.tokens(k[1], (B.RAW / "text" / fy / f"{k[1]}.txt").read_text(encoding="utf-8"), names) for k in keys}
    vec = TfidfVectorizer(analyzer=lambda k: toks[k], min_df=B.MIN_DF, max_df=B.MAX_DF, sublinear_tf=True)
    X = vec.fit_transform(keys).tocsr()
    vocab = np.array(vec.get_feature_names_out())
    idx = {k[1]: i for i, k in enumerate(keys)}
    M24, nb24 = tables[fy]
    p24 = {tuple(sorted((a, b))) for a in nb24 for b in nb24[a]}
    cross24 = [(a, b) for a, b in p24 if sector(a, ind) != sector(b, ind)]
    cross24.sort(key=lambda p: -M24.loc[p[0], p[1]])
    md.append(f"FY2024 年度表 top-5 的跨大類配對 {len(cross24)} 個；cosine 最高 12 個與貢獻最大的詞：\n")
    md.append("| 配對 | cosine | 貢獻最大的 n-gram |")
    md.append("|---|---|---|")
    for a, b in cross24[:12]:
        v = X[idx[a]].multiply(X[idx[b]]).toarray().ravel()
        top = np.argsort(-v)[:8]
        md.append(f"| {a} {nm[a]} – {b} {nm[b]} | {M24.loc[a, b]:.3f} | " +
                  "、".join(vocab[t].replace("en:", "") for t in top if v[t] > 0) + " |")
    lowest = sorted(((M24.loc[a, b], a, b) for a, b in p24))[:10]
    md.append("\n最低 cosine 的 10 個 top-5 配對（無真正同業的公司被迫配到的鄰居）：" +
              "、".join(f"{nm[a]}–{nm[b]} {v:.3f}" for v, a, b in lowest) + "。")
    indeg = Counter(x for c in nb24 for x in nb24[c])
    md.append("\nFY2024 被最多公司列入 top-5 的（hub）：" +
              "、".join(f"{nm[c]} {k}" for c, k in indeg.most_common(6)) + "。\n")

    (OUT / "checks.md").write_text("# text_peer 檢查結果（text_peer_check.py 產生）\n\n" + "\n".join(md) + "\n",
                                   encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
