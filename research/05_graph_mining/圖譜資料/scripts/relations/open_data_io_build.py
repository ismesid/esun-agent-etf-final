"""Build io_link edges (company-level, industry-level up/downstream from DGBAS IO tables) and the
company -> upstream/downstream sector table.

Method (see relations/open_data/README.md for the reasoning):
1. For each table vintage, from the domestic-product transaction table Z (row u supplies column d):
     a[u,d] = Z[u,d] / X[d]   input coefficient: share of d's total input bought from domestic u
     b[u,d] = Z[u,d] / X[u]   output-distribution coefficient: share of u's output sold to d
   A sector pair u->d (u != d) is linked when max(a, b) >= TAU (1%).  Same-sector pairs are never linked.
2. company_sector.csv gives each company 1-3 sectors with revenue shares w; only its main sector and
   sectors with w >= MIN_SHARE_PCT (20%) take part in company-level edges.  A candidate edge j->i
   (j upstream) exists when some sector pair (u of j, d of i) is linked; as i's upstream it is ranked by
   a[u,d]*w_j,u*w_i,d, as j's downstream by b[u,d]*w_j,u*w_i,d (best sector pair for each).
3. Degree cap K = 5 upstream and 5 downstream io_link edges per company, filled round-robin: in each
   round every company takes its best remaining upstream candidate (ranked by a x own share) and
   downstream candidate (b x own share) whose partner still has capacity; within a sector pair pure
   players (share >= 50%), then edges selected at the previous rebalance (stability), then larger
   market caps come first.  Companies pick in a fixed order within a vintage (market cap at the
   table's release; later listings appended).
   Wholesale/retail companies supply only sectors that use the goods they trade
   (relations/open_data/manual_trade_goods.csv).
   Fallback: a company left with no upstream (downstream) edge takes up to 2 candidates with
   0.5% <= max(a,b) < 1% (partners may then exceed K by up to 3); visible as weight < 0.01.
4. Point in time: the selection is redone on the table's release date, every 1 January and the month
   after a target company lists, until the next table; only companies already listed (monthly market cap present in the month before; MOPS listing
   date after 2024-12) take part, and market cap is that of the previous month-end.  Consecutive
   identical selections are merged into one row (valid_from .. valid_to).
Outputs: raw/open_data/parts/io_link.csv (merged into relations/open_data/edges.csv by open_data_merge.py)
         relations/open_data/company_sector_links.csv
Usage:  python -I scripts/relations/open_data_io_build.py
"""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import EDGE_FIELDS, OUT, RAW, ROOT, log  # noqa: E402

DER = RAW / "io_table" / "derived"
TAU = 0.01
TAU_FALLBACK = 0.005   # only for a company left without any upstream (or downstream) io_link edge
K = 5
K_FALLBACK = 2         # fallback edges per side; partner cap relaxed to K + 3
TOP_SECTORS = 5
MIN_SHARE_PCT = 20     # secondary sectors below this revenue share do not create company-level edges

# valid_from = first date the table was verifiably public (see README "各年表發布日")
VINTAGES = [
    {"vintage": "IO2006", "label": "民國95年產業關聯表 52 部門 國產品交易表", "valid_from": date(2010, 1, 27),
     "source_ref": "https://ws.dgbas.gov.tw/public/attachment/012716215571.xls",
     "date_note": "檔案 Last-Modified 2010-01-27；編製報告出版 民國99年1月"},
    {"vintage": "IO2011", "label": "民國100年產業關聯表 166 部門 國產品交易表", "valid_from": date(2015, 3, 26),
     "source_ref": "https://ws.dgbas.gov.tw/public/data/dgbas03/bs6/iotable/100/f10016607.xls",
     "date_note": "f10016607.xls Last-Modified 2015-03-26（編製報告出版 民國104年1月，僅含 52 部門）"},
    {"vintage": "IO2016", "label": "民國105年產業關聯表 164 部門 國產品交易表", "valid_from": date(2019, 11, 29),
     "source_ref": "https://ws.dgbas.gov.tw/public/data/dgbas03/bs6/iotable/105/f105c09.xlsx",
     "date_note": "f105c09.xlsx Last-Modified 2019-11-29；背景說明：民國108年發布"},
    {"vintage": "IO2021", "label": "民國110年產業關聯表 163 部門 國產品交易表", "valid_from": date(2025, 5, 21),
     "source_ref": "https://data.gov.tw/dataset/173551",
     "date_note": "data.gov.tw 上架 2025-05-21（結果簡要說明 PDF 建立於 2024-11-27，但 163 部門表最早公開日無法查證，取較晚值）"},
]


def coefficients(vint):
    z = pd.read_csv(DER / f"io_{vint}_Z.csv")
    x = pd.read_csv(DER / f"io_{vint}_sectors.csv").set_index("sector")["output"]
    z = z[(z["supplier"] != z["buyer"]) & (z["value"] > 0)].copy()
    z["a"] = z["value"] / z["buyer"].map(x)
    z["b"] = z["value"] / z["supplier"].map(x)
    z = z.replace([np.inf, -np.inf], np.nan).dropna(subset=["a", "b"])
    z["coef"] = z[["a", "b"]].max(axis=1)
    return z


def listing_info():
    mc = pd.read_parquet(ROOT / "raw" / "nodedata" / "market" / "market_cap_monthly.parquet")
    pack = pd.read_csv(RAW / "sector_map" / "pack" / "companies.csv", dtype=str, keep_default_na=False)
    lst = {}
    for r in pack.itertuples():
        try:
            y, m, d = (int(p) for p in r.listing_date_roc.split("/"))
            lst[r.node_id] = date(y + 1911, m, d)
        except ValueError:
            pass
    return mc, lst


def eligible_and_size(codes, mc, lst, when):
    """Companies listed before `when` and their market cap at the previous month-end (point in time)."""
    prev = pd.Timestamp(when) - pd.offsets.MonthEnd(1)
    last = mc.index.max()
    out = {}
    for c in codes:
        if prev <= last:
            s = mc[c].loc[:prev].dropna() if c in mc.columns else pd.Series(dtype=float)
            if len(s) and s.index.max() >= prev - pd.Timedelta(days=40):
                out[c] = float(s.iloc[-1])
        else:  # beyond the market-cap file (2024-12): listing date from MOPS, size = last known cap
            if c in lst and lst[c] < when:
                s = mc[c].dropna() if c in mc.columns else pd.Series(dtype=float)
                out[c] = float(s.iloc[-1]) if len(s) else 0.0
    return out


GOODS_52 = {"076": "25_電子零組件", "077": "25_電子零組件", "078": "25_電子零組件", "079": "25_電子零組件",
            "080": "25_電子零組件", "081": "26_電腦、電子及光學產品", "082": "26_電腦、電子及光學產品",
            "083": "26_電腦、電子及光學產品", "084": "26_電腦、電子及光學產品", "092": "27_電力設備",
            "058": "17_化學製品", "051": "16_化學材料", "068": "22_鋼鐵", "097": "29_汽車及其零件",
            "026": "06_加工食品", "028": "07_飲料"}


def trade_goods(vint):
    """node_id -> goods sectors (this vintage's codes) for wholesale/retail companies, from
    relations/open_data/manual_trade_goods.csv (110 codes) via the official concordance / GOODS_52."""
    tg = pd.read_csv(OUT / "manual_trade_goods.csv", dtype=str, keep_default_na=False)
    conc = pd.read_csv(DER / "concordance_110_105_100.csv")
    to = {"IO2016": conc.sort_values("n_products").groupby("s110")["s105"].last().to_dict(),
          "IO2011": conc.sort_values("n_products").groupby("s110")["s100"].last().to_dict()}
    out = {}
    for r in tg.itertuples():
        gs = set()
        for g in r.goods_110.split(";"):
            if vint == "IO2021":
                gs.add(g)
            elif vint == "IO2006":
                gs.add(GOODS_52[g[:3]])
            else:
                gs.add(to[vint][g])
        out[r.node_id] = gs
    return out


def is_trade(sector):
    return any(k in sector for k in ("批發", "零售", "商品經紀"))


def candidates(cs, coef, goods):
    """All company pairs j->i linked through a passing sector pair (max(a,b) >= TAU).
    Two rankings per pair: score_a = a*w_j*w_i (how much the customer i depends on j's sector, used when
    i picks its upstream) and score_b = b*w_j*w_i (how much the supplier j's sector sells to i's sector,
    used when j picks its downstream).  Each keeps the company pair's best sector pair for that score."""
    link = coef[coef["coef"] >= TAU_FALLBACK][["supplier", "buyer", "a", "b", "coef"]]
    # a sector stands for a company only if it is its main sector or >= MIN_SHARE_PCT of its revenue
    # (otherwise e.g. a car distributor's 12% leasing line makes it a "supplier" of convenience stores)
    memb = cs.loc[(cs["sector_rank"] == 1) | (cs["share_pct"] >= MIN_SHARE_PCT),
                  ["node_id", "sector", "share_pct"]].copy()
    memb["w"] = memb["share_pct"].clip(lower=1) / 100.0
    up = memb.rename(columns={"node_id": "src", "sector": "supplier", "w": "w_src"})
    dn = memb.rename(columns={"node_id": "dst", "sector": "buyer", "w": "w_dst"})
    c = link.merge(up[["src", "supplier", "w_src"]], on="supplier").merge(
        dn[["dst", "buyer", "w_dst"]], on="buyer")
    c = c[c["src"] != c["dst"]].copy()
    # Trade sectors (wholesale/retail) are heterogeneous: a car dealer and a chip distributor are both
    # "批發".  A trade company may supply sector d only if one of its goods sectors g is d itself or
    # is linked to d (coef[g,d] >= TAU); trade companies without a goods entry supply nobody.
    linked = set(zip(link.loc[link["coef"] >= TAU, "supplier"], link.loc[link["coef"] >= TAU, "buyer"]))
    keep = [not is_trade(u) or any(g == d or (g, d) in linked for g in goods.get(j, ()))
            for j, u, d in zip(c["src"], c["supplier"], c["buyer"])]
    c = c[keep]
    c["fallback"] = c["coef"] < TAU
    c["score_a"] = c["a"] * c["w_src"] * c["w_dst"]
    c["score_b"] = c["b"] * c["w_src"] * c["w_dst"]
    by_a = c.sort_values("score_a", ascending=False).drop_duplicates(["src", "dst"])
    by_b = c.sort_values("score_b", ascending=False).drop_duplicates(["src", "dst"])
    return by_a, by_b


def select(cand, size, prev=frozenset(), order_hint=None):
    """Round-robin ("draft") selection with a hard cap of K upstream and K downstream io_link edges per
    company.  In round r every company (largest market cap first) that has fewer than r upstream edges
    takes its best remaining upstream candidate whose partner still has downstream capacity; likewise
    for downstream.  Ranking of a focal company's candidates: importance of the sector pair to the
    focal company (a * focal share for upstream, b * focal share for downstream), then partners whose
    share in that sector is >= 50% (pure players represent the sector better), then larger market cap.
    A plain greedy-by-score pass would give all slots of a crowded sector pair to the largest firms and
    leave small firms with none."""
    by_a, by_b = cand
    ok = set(size)
    fb_a = by_a[by_a["fallback"] & by_a["src"].isin(ok) & by_a["dst"].isin(ok)]
    fb_b = by_b[by_b["fallback"] & by_b["src"].isin(ok) & by_b["dst"].isin(ok)]
    by_a, by_b = by_a[~by_a["fallback"]], by_b[~by_b["fallback"]]
    ups, downs = {}, {}
    for r in by_a[by_a["src"].isin(ok) & by_a["dst"].isin(ok)].itertuples():
        ups.setdefault(r.dst, []).append((-r.a * r.w_dst, -(r.w_src >= 0.5), -((r.src, r.dst) in prev),
                                          -size[r.src], r.src, r))
    for r in by_b[by_b["src"].isin(ok) & by_b["dst"].isin(ok)].itertuples():
        downs.setdefault(r.src, []).append((-r.b * r.w_src, -(r.w_dst >= 0.5), -((r.src, r.dst) in prev),
                                            -size[r.dst], r.dst, r))
    for d in (ups, downs):
        for k in d:
            d[k].sort(key=lambda t: t[:5])
            d[k].reverse()  # pop() from the end = best
    indeg, outdeg, chosen = {}, {}, {}
    hint = order_hint or {}
    order = sorted(ok, key=lambda c: (hint.get(c, 1e18), -size[c], c))
    for rnd in range(1, K + 1):
        for c in order:
            if indeg.get(c, 0) < rnd:
                lst = ups.get(c, [])
                while lst:
                    *_, p, row = lst.pop()
                    if (p, c) in chosen or outdeg.get(p, 0) >= K:
                        continue
                    chosen[(p, c)] = (row, "up")
                    indeg[c] = indeg.get(c, 0) + 1
                    outdeg[p] = outdeg.get(p, 0) + 1
                    break
            if outdeg.get(c, 0) < rnd:
                lst = downs.get(c, [])
                while lst:
                    *_, p, row = lst.pop()
                    if (c, p) in chosen or indeg.get(p, 0) >= K:
                        continue
                    chosen[(c, p)] = (row, "down")
                    outdeg[c] = outdeg.get(c, 0) + 1
                    indeg[p] = indeg.get(p, 0) + 1
                    break
    # fallback pass: a company with no upstream (downstream) edge at TAU takes up to K_FALLBACK
    # candidates with TAU_FALLBACK <= coef < TAU; partners may exceed K by up to 3 for these.
    for c in order:
        for side, fb in (("up", fb_a), ("down", fb_b)):
            deg = indeg.get(c, 0) if side == "up" else outdeg.get(c, 0)
            if deg > 0:
                continue
            q = fb[fb["dst"] == c] if side == "up" else fb[fb["src"] == c]
            q = q.assign(_s=q["score_a"] if side == "up" else q["score_b"],
                         _p=[size[x] for x in (q["src"] if side == "up" else q["dst"])])
            got = 0
            for r in q.sort_values(["_s", "_p"], ascending=False).itertuples():
                key = (r.src, r.dst)
                p = r.src if side == "up" else r.dst
                pdeg = outdeg.get(p, 0) if side == "up" else indeg.get(p, 0)
                if key in chosen or pdeg >= K + 3:
                    continue
                chosen[key] = (r, side + "_fallback")
                indeg[r.dst] = indeg.get(r.dst, 0) + 1
                outdeg[r.src] = outdeg.get(r.src, 0) + 1
                got += 1
                if got == K_FALLBACK:
                    break
    rows = []
    for (src, dst), (r, how) in chosen.items():
        rows.append({"src": src, "dst": dst, "supplier": r.supplier, "buyer": r.buyer, "a": r.a, "b": r.b,
                     "coef": r.coef, "w_src": r.w_src, "w_dst": r.w_dst,
                     "picked_by": (f"{dst} 的上游" if how.startswith("up") else f"{src} 的下游")
                     + ("（備援：係數 0.5%–1%，該公司在 1% 門檻下無此方向的邊）" if how.endswith("fallback") else "")})
    return pd.DataFrame(rows, columns=["src", "dst", "supplier", "buyer", "a", "b", "coef", "w_src",
                                       "w_dst", "picked_by"])


def rebalance_dates(i, codes, mc, lst):
    """Table release date, every 1 January, and the 1st of the month after a target company's listing
    (first month with a market cap; MOPS listing date after the market-cap file ends)."""
    v = VINTAGES[i]
    end = VINTAGES[i + 1]["valid_from"] if i + 1 < len(VINTAGES) else date(2026, 12, 31)
    ds = {v["valid_from"]} | {date(y, 1, 1) for y in range(v["valid_from"].year + 1, end.year + 1)
                              if date(y, 1, 1) < end}
    for c in codes:
        s = mc[c].dropna() if c in mc.columns else pd.Series(dtype=float)
        first = s.index.min().date() if len(s) else lst.get(c)
        if first is None:
            continue
        nxt = date(first.year + (first.month == 12), first.month % 12 + 1, 1)
        if v["valid_from"] < nxt < end:
            ds.add(nxt)
    return sorted(ds), (VINTAGES[i + 1]["valid_from"] if i + 1 < len(VINTAGES) else None)


def main():
    cs_all = pd.read_csv(OUT / "company_sector.csv", dtype={"node_id": str})
    names = cs_all.drop_duplicates("node_id").set_index("node_id")["name"].to_dict()
    mc, lst = listing_info()
    edges, links = [], []
    for i, v in enumerate(VINTAGES):
        vint = v["vintage"]
        coef = coefficients(vint)
        cs = cs_all[cs_all["io_vintage"] == vint]
        cand = candidates(cs, coef, trade_goods(vint))
        log(f"{vint}: {int((coef['coef'] >= TAU).sum())} sector pairs >= {TAU}, {len(cand[0])} candidate company pairs")
        # company -> top upstream / downstream sectors (all sectors, not only those with companies)
        for r in cs.itertuples():
            upq = coef[coef["buyer"] == r.sector].nlargest(TOP_SECTORS, "a")
            dnq = coef[coef["supplier"] == r.sector].nlargest(TOP_SECTORS, "b")
            for side, q, col, other in (("upstream", upq, "a", "supplier"), ("downstream", dnq, "b", "buyer")):
                for k, s in enumerate(q.itertuples()):
                    links.append({"node_id": r.node_id, "name": r.name, "io_vintage": vint,
                                  "valid_from": v["valid_from"].isoformat(),
                                  "valid_to": VINTAGES[i + 1]["valid_from"].isoformat() if i + 1 < len(VINTAGES) else "",
                                  "own_sector": r.sector,
                                  "own_share_pct": r.share_pct, "side": side, "rank": k + 1,
                                  "other_sector": getattr(s, other), "coef": round(getattr(s, col), 6),
                                  "coef_type": "input_coef_a" if side == "upstream" else "output_share_b",
                                  "a": round(s.a, 6), "b": round(s.b, 6)})
        dates, vend = rebalance_dates(i, sorted(set(cs["node_id"])), mc, lst)
        snaps, prev, hint = [], frozenset(), {}
        for d in dates:
            size = eligible_and_size(sorted(set(cs["node_id"])), mc, lst, d)
            for c in sorted(size, key=lambda c: (-size[c], c)):   # order fixed within a vintage
                hint.setdefault(c, len(hint))
            sel = select(cand, size, prev, hint)
            prev = frozenset(zip(sel["src"], sel["dst"]))
            snaps.append((d, sel))
            log(f"  {vint} rebalance {d}: {len(size)} listed, {len(sel)} edges")
        # merge consecutive identical (src,dst) into intervals
        active = {}
        for k, (d, sel) in enumerate(snaps):
            cur = {(r.src, r.dst): r for r in sel.itertuples()}
            for key in list(active):
                if key not in cur:
                    active[key]["valid_to"] = d.isoformat()
                    edges.append(active.pop(key))
            for key, r in cur.items():
                if key not in active:
                    active[key] = {
                        "src": r.src, "dst": r.dst, "src_raw": names.get(r.src, r.src),
                        "dst_raw": names.get(r.dst, r.dst), "relation": "io_link", "directed": "Y",
                        "weight": round(r.coef, 6), "weight_type": "io_coef", "confidence": "D",
                        "period": vint, "valid_from": d.isoformat(), "valid_to": "",
                        "source_type": "io_table", "source_ref": v["source_ref"],
                        "source_page": f"{r.supplier} → {r.buyer}",
                        "snippet": f"a={r.a:.4f}（{r.buyer} 的投入有 {r.a:.1%} 購自國產 {r.supplier}）；"
                                   f"b={r.b:.4f}（{r.supplier} 國產品 {r.b:.1%} 售予 {r.buyer}）",
                        "extracted_by": "rule", "verified": "none",
                        "notes": (f"{v['label']}；src 部門比重 {r.w_src:.0%}、dst 部門比重 {r.w_dst:.0%}"
                                  f"（部門與比重見 company_sector.csv）；由 {r.picked_by}選入；每家上下游各 ≤{K} 條；"
                                  f"valid_from={v['date_note'] if d == v['valid_from'] else '重選日（年初或新掛牌）' + d.isoformat()}")}
        for key, e in active.items():
            e["valid_to"] = vend.isoformat() if vend else ""
            edges.append(e)
    parts = RAW / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(edges, columns=[f for f in EDGE_FIELDS if f != "rel_id"]).to_csv(
        parts / "io_link.csv", index=False, encoding="utf-8")
    pd.DataFrame(links).to_csv(OUT / "company_sector_links.csv", index=False, encoding="utf-8")
    log(f"io_link: {len(edges)} edge rows; company_sector_links: {len(links)} rows")


if __name__ == "__main__":
    main()
