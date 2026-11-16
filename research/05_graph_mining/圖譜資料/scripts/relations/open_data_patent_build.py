"""Build tech_peer edges: technology similarity of Taiwan listed companies from granted TW invention
patents (TIPO), in the spirit of Jaffe (1986) / Lee, Sun, Wang & Zhang (2019, JFE "Technological links
and predictable returns").

- Patent -> companies via raw/open_data/patent/applicant_map.csv (exact legal-name matches + reviewed
  LLM aliases with from_year; a patent counts for a company once even if several of its names apply).
- Technology vector = fractional count of IPC main groups (e.g. H01L21, H01L23; each patent's distinct
  main groups share weight 1).  Subclasses (H01L) were too coarse: most chip firms had cosine ~1.0.
  The task asked for CPC: TW patents carry IPC, of which CPC is a refinement.
- Rolling 5-year windows of grant (公告) dates, one per calendar year Y (window Y-4..Y), Y = 2012..2025.
- A company needs >= MIN_PAT patents in the window.  Peers must be listed when the window becomes valid
  (monthly market cap in the previous month; after 2024-12: still in ref/name_dict.csv).
- For every target company (T0 + T1 Taiwan-listed) the K=5 most similar peers by cosine (cosine >= 0.1);
  edges are the
  union of these lists, undirected (src < dst), weight = cosine, confidence D.
- valid_from = the day after the last gazette date in the window; valid_to = next window's valid_from.
Output: raw/open_data/parts/tech_peer.csv
Usage:  python -I scripts/relations/open_data_patent_build.py
"""
import glob
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import EDGE_FIELDS, NAME_DICT, RAW, ROOT, log, target_companies  # noqa: E402
from open_data_patent_applicants import norm  # noqa: E402

PAT = RAW / "patent"
K = 5
MIN_PAT = 10
MIN_COS = 0.1   # peers below this cosine are not technology peers in any useful sense
YEARS = range(2012, 2026)
API = "https://cloud.tipo.gov.tw/S220/opdataapi/api/PatentRights"


def load_patents(amap):
    """Rows: company, year, publish_date, ipc subclasses, from_year, to_year.  An alias counts only for
    windows whose END year lies in [from_year, to_year] (merger/acquisition/delisting years): once a
    predecessor's portfolio belongs to the company all of it counts, before that none of it does; a
    delisted company's own code is used for windows up to its last year."""
    by_name = defaultdict(list)
    for r in amap.itertuples():
        fy = int(float(r.from_year)) if str(r.from_year).strip() else 0
        ty = int(float(r.to_year)) if str(r.to_year).strip() else 9999
        by_name[r.applicant_zh].append((r.node_id, fy, ty))
    recs = []
    for f in sorted(glob.glob(str(PAT / "tipo" / "compact" / "*.csv.gz"))):
        d = pd.read_csv(f, dtype=str, keep_default_na=False)
        for r in d.itertuples():
            y = int(r.publish_date[:4])
            comps = {}
            for a in r.applicants.split("|"):
                for code, fy, ty in by_name.get(norm(a.split("::")[0]), ()):
                    f0, t0 = comps.get(code, (fy, ty))
                    comps[code] = (min(f0, fy), max(t0, ty))
            if not comps:
                continue
            subs = sorted({i.split("/")[0].strip() for i in r.ipc.split("|") if len(i) >= 4})
            if not subs:
                continue
            for c, (fy, ty) in comps.items():
                recs.append((c, y, r.publish_date, tuple(subs), fy, ty))
    return pd.DataFrame(recs, columns=["node_id", "year", "publish_date", "subs", "from_year", "to_year"])


def last_gazette(pats, y):
    d = pats.loc[pats["year"] == y, "publish_date"].max()
    yy, mm, dd = (int(p) for p in d.split("/"))
    return date(yy, mm, dd)


def eligible(codes, mc, nd_codes, when):
    prev = pd.Timestamp(when) - pd.offsets.MonthEnd(1)
    if prev <= mc.index.max():
        row = mc.loc[:prev].tail(1)
        return {c for c in codes if c in mc.columns and pd.notna(row[c].iloc[0])}
    last = mc.iloc[-1]
    return {c for c in codes if c in nd_codes and (c not in mc.columns or pd.notna(last.get(c)))}


def main():
    amap = pd.read_csv(PAT / "applicant_map.csv", dtype=str, keep_default_na=False)
    pats = load_patents(amap)
    log(f"patents linked to listed companies: {len(pats)} company-patent rows, {pats['node_id'].nunique()} companies")
    targets = {r["node_id"]: r["name"] for r in target_companies()}
    nd = pd.read_csv(NAME_DICT, dtype=str, keep_default_na=False)
    short = dict(zip(nd["code"], nd["name_short"]))
    short.update(targets)
    for r in amap.itertuples():   # delisted codes are not in name_dict: show the applicant name
        short.setdefault(r.node_id, r.applicant_zh)
    mc = pd.read_parquet(ROOT / "raw" / "nodedata" / "market" / "market_cap_monthly.parquet")
    nd_codes = set(nd["code"])
    method = amap.groupby("node_id")["method"].agg(lambda s: "+".join(sorted(set(s)))).to_dict()
    windows = []
    for y in YEARS:
        if y not in set(pats["year"]):
            continue
        windows.append((y, last_gazette(pats, y) + timedelta(days=1)))
    edges = []
    for k, (y, vf) in enumerate(windows):
        vt = windows[k + 1][1].isoformat() if k + 1 < len(windows) else ""
        w = pats[(pats["year"] >= y - 4) & (pats["year"] <= y) & (pats["from_year"] <= y) & (pats["to_year"] >= y)]
        npat = w.groupby("node_id").size()
        comps = sorted(npat[npat >= MIN_PAT].index)
        subs = sorted({s for t in w["subs"] for s in t})
        col = {s: i for i, s in enumerate(subs)}
        idx = {c: i for i, c in enumerate(comps)}
        m = np.zeros((len(comps), len(subs)))
        for r in w[w["node_id"].isin(idx)].itertuples():
            for s in r.subs:
                m[idx[r.node_id], col[s]] += 1.0 / len(r.subs)
        norms = np.linalg.norm(m, axis=1, keepdims=True)
        mn = m / np.where(norms == 0, 1, norms)
        sim = mn @ mn.T
        peers_ok = eligible(comps, mc, nd_codes, vf)
        pairs = {}
        for c in comps:
            if c not in targets:
                continue
            i = idx[c]
            order = np.argsort(-sim[i])
            got = 0
            for j in order:
                p = comps[j]
                if sim[i, j] < MIN_COS:
                    break
                if p == c or p not in peers_ok:
                    continue
                key = tuple(sorted((c, p)))
                pairs.setdefault(key, {"cos": float(sim[i, j]), "chosen_by": set()})["chosen_by"].add(c)
                got += 1
                if got == K:
                    break
        for (a, b), v in pairs.items():
            shared = mn[idx[a]] * mn[idx[b]]
            top = np.argsort(-shared)[:3]
            snippet = "主要共同 IPC 主目：" + "、".join(f"{subs[t]}({shared[t]:.2f})" for t in top if shared[t] > 0)
            edges.append({
                "src": a, "dst": b, "src_raw": short.get(a, a), "dst_raw": short.get(b, b),
                "relation": "tech_peer", "directed": "N", "weight": round(v["cos"], 4), "weight_type": "cosine",
                "confidence": "D", "period": f"PAT{y - 4}-{y}", "valid_from": vf.isoformat(), "valid_to": vt,
                "source_type": "patent",
                "source_ref": f"{API}?applclass=1&publishbdate={y - 4}0101&publishedate={y}1231",
                "source_page": f"n_patents {a}={int(npat[a])}, {b}={int(npat[b])}",
                "snippet": snippet, "extracted_by": "rule", "verified": "none",
                "notes": (f"TIPO 發明專利公告 {y - 4}-{y}；IPC 主目分數計數 cosine；top-{K} 由 "
                          f"{'、'.join(sorted(v['chosen_by']))} 選出；專利權人對應 {a}:{method.get(a, '')} "
                          f"{b}:{method.get(b, '')}")})
        log(f"window {y - 4}-{y} valid_from {vf}: {len(comps)} companies >= {MIN_PAT} patents, "
            f"{sum(c in targets for c in comps)} targets, {len(pairs)} edges")
    parts = RAW / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(edges, columns=[f for f in EDGE_FIELDS if f != "rel_id"]).to_csv(
        parts / "tech_peer.csv", index=False, encoding="utf-8")
    log(f"tech_peer: {len(edges)} edge rows")


if __name__ == "__main__":
    main()
