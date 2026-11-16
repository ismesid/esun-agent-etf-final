"""Build text_peer edges: annual-report business-description similarity (Hoberg-Phillips style).

Input : raw/text_peer/extract_log.csv + raw/text_peer/text/FY20xx/<code>.txt  (text_peer_extract.py)
        nodes.csv, ref/name_dict.csv                     names to strip, T0 list (read-only)
        raw/ref_src/TWSE_t187ap03_L.json, TPEx_mopsfin_t187ap03_O.json, raw/nodedata/market/
        market_cap_monthly.parquet                       listing dates (read-only)
Output: relations/text_peer/edges.csv                    relation = text_peer (undirected)
        raw/text_peer/sim/FY20xx_matrix.csv              full cosine matrix of each fiscal-year corpus
        raw/text_peer/sim/snapshots.parquet              cosine of every pair at every snapshot (long)
        raw/text_peer/sim/snapshots.csv                  snapshot dates, corpus size

Text -> vector (same for every corpus):
  NFKC; delete whitespace; remove the company's own names (簡稱、全名、全名去「股份有限公司」、英文簡稱、
  nodes aliases, and the first two Chinese characters of the 簡稱, e.g. 長榮 for both 長榮 and 長榮航),
  the template phrases of 年報應行記載事項準則 (業務範圍、營業比重、產業概況 ...) and the chapter titles
  that designed reports repeat on every page (公司治理報告、致股東報告書 ...); tokens = Chinese character 2- and 3-grams inside runs of Chinese characters (never across
  punctuation or digits) + lower-cased English/alphanumeric words (dram, pcb, 5g ...; pure numbers
  dropped). TF-IDF with sublinear tf, min_df = 2 documents, max_df = 50% of documents, l2-normalised;
  similarity = cosine.

Point in time (the reason edges are built from snapshots, not from one table per year):
  A firm's top-k depends on every other firm's text, and ~10% of reports are uploaded months later
  (revised versions). So the corpus is rebuilt at every snapshot date d = every report upload date
  (plus listing dates): each firm that is listed on TWSE/TPEx by d contributes its latest report
  uploaded on or before d (at most MAX_AGE_DAYS old). TF-IDF is fitted on that corpus only. Each firm
  links to its K most similar firms; the union is the undirected edge set at d. Nothing is computed
  before the corpus has MIN_CORPUS firms (first season: FY2022 reports, spring 2023).
  An edge row covers a run of consecutive snapshots in which the pair stays in the edge set with the
  same two texts. valid_from = the snapshot date the row starts (normally the later upload date of the
  two reports, as in edges.csv); valid_to = the snapshot date it is replaced or dropped (blank if still
  active). Usage rule as everywhere: decision date t uses rows with valid_from < t <= valid_to.
  weight = cosine at valid_from.

Run: python -u text_peer_build.py
"""
import csv
import json
import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parents[2]            # TZZ/圖譜資料
RAW = ROOT / "raw" / "text_peer"
SIM = RAW / "sim"
OUTDIR = ROOT / "relations" / "text_peer"

K = 5
MIN_CORPUS = 100        # firms needed before any edge is emitted
MAX_AGE_DAYS = 550      # a report older than this no longer represents the firm
NGRAMS = (2, 3)
MIN_DF, MAX_DF = 2, 0.5

FIELDS = ["rel_id", "src", "dst", "src_raw", "dst_raw", "relation", "directed", "weight", "weight_type",
          "confidence", "period", "valid_from", "valid_to", "source_type", "source_ref", "source_page",
          "snippet", "extracted_by", "verified", "notes"]

# Template phrases of the 營運概況 chapter (年報應行記載事項準則) and units; every report has them.
BOILERPLATE = ["業務內容", "業務範圍", "所營業務之主要內容", "所營業務", "主要內容", "營業比重", "目前之商品",
               "服務項目", "計畫開發之新商品", "計劃開發之新商品", "產業概況", "產業之現況與發展",
               "上、中、下游之關聯性", "上中下游之關聯性", "產品之各種發展趨勢及競爭情形", "技術及研發概況",
               "研發費用", "開發成功之技術或產品", "長、短期業務發展計畫", "短期業務發展計畫", "長期業務發展計畫",
               "營運概況", "新台幣", "新臺幣", "仟元", "千元", "百萬元", "民國", "年度", "本公司", "子公司",
               "合併公司", "本集團", "股份有限公司", "有限公司", "年報",
               # chapter titles: designed reports repeat them as running headers / side tabs on every page
               "致股東報告書", "公司簡介", "公司治理報告", "募資情形", "資金運用計畫執行情形", "財務概況",
               "財務狀況及財務績效之檢討分析與風險管理事項", "財務狀況及財務績效之檢討分析與風險事項",
               "財務狀況及財務績效之檢討分析", "風險管理事項", "特別記載事項", "市場及產銷概況", "從業員工",
               "環保支出資訊", "勞資關係", "資通安全管理", "重要契約"]
BOILERPLATE.sort(key=len, reverse=True)
CJK_RUN = re.compile(r"[一-鿿]+")
EN_WORD = re.compile(r"[a-z][a-z0-9\-\+]*[a-z0-9]|[0-9]+[a-z][a-z0-9]*")


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def nfkc(s):
    return unicodedata.normalize("NFKC", s)


# ---------------------------------------------------------------- names and listing dates
def load_names():
    """{code: [own name strings, longest first]} for every T0 firm."""
    nodes = {r["node_id"]: r for r in read_csv(ROOT / "nodes.csv")}
    nd = {r["code"]: r for r in read_csv(ROOT / "ref" / "name_dict.csv")}
    out = {}
    for code, n in nodes.items():
        if n["graph_tier"] != "T0":
            continue
        names = {n["name"], *n["aliases"].split(";")}
        short = n["name"]
        if code in nd:
            r = nd[code]
            names |= {r["name_short"], r["name_full"], r["name_full"].replace("股份有限公司", ""), r["name_en_short"]}
            short = r["name_short"] or short
        stem = re.sub(r"[^一-鿿]", "", short)[:2]
        if len(stem) == 2:
            names.add(stem)
        out[code] = sorted({nfkc(x).strip() for x in names if x and len(x.strip()) >= 2}, key=len, reverse=True)
    return out, nodes


def listing_dates(codes):
    """Earliest evidence that the stock trades on TWSE/TPEx: OpenAPI 上市/上櫃日期 or the first
    month-end with a market cap in the official daily tables (catches TPEx -> TWSE transfers)."""
    out = {}
    for fn, key, field in [("TWSE_t187ap03_L.json", "公司代號", "上市日期"),
                           ("TPEx_mopsfin_t187ap03_O.json", "SecuritiesCompanyCode", "DateOfListing")]:
        for r in json.load(open(ROOT / "raw" / "ref_src" / fn, encoding="utf-8")):
            v = re.sub(r"\D", "", r.get(field) or "")
            if len(v) == 8:
                out[r[key]] = min(out.get(r[key], "9999"), f"{v[:4]}-{v[4:6]}-{v[6:]}")
    mc = pd.read_parquet(ROOT / "raw" / "nodedata" / "market" / "market_cap_monthly.parquet")
    for c in codes:
        if c in mc.columns:
            fv = mc[c].first_valid_index()
            if fv is not None:
                out[c] = min(out.get(c, "9999"), fv.strftime("%Y-%m-%d"))
    return {c: out.get(c) for c in codes}


# ---------------------------------------------------------------- text -> tokens
def tokens(code, text, names):
    t = nfkc(text)
    for nm in names.get(code, []):
        t = t.replace(nm, " ")
    # join first: vertical side tabs come out one character per line
    joined = re.sub(r"\s+", "", t)
    for nm in names.get(code, []):
        joined = joined.replace(nm, "|")
    for b in BOILERPLATE:
        joined = joined.replace(b, "|")
    toks = []
    for run in CJK_RUN.findall(joined):
        for n in NGRAMS:
            toks += [run[i:i + n] for i in range(len(run) - n + 1)]
    toks += ["en:" + w for w in EN_WORD.findall(t.lower())]
    return toks


def cosine(keys, toks):
    """Cosine matrix of the documents `keys` (TF-IDF fitted on exactly these documents)."""
    vec = TfidfVectorizer(analyzer=lambda k: toks[k], min_df=MIN_DF, max_df=MAX_DF, sublinear_tf=True)
    X = vec.fit_transform(keys)
    S = (X @ X.T).toarray()
    np.fill_diagonal(S, np.nan)
    return S


def ranks(S):
    """rank[i, j] = position of j in i's neighbour list (1 = most similar)."""
    order = np.argsort(-np.nan_to_num(S, nan=-9), axis=1)
    R = np.empty_like(order)
    rows = np.arange(S.shape[0])[:, None]
    R[rows, order] = np.arange(1, S.shape[1] + 1)[None, :]
    return R


# ---------------------------------------------------------------- main
def main():
    names, nodes = load_names()
    t0 = sorted(names)
    # v2 (預登記_圖特徵檢定_v2_供應.md) used FY2018+ only; v4 uses every year FY2012-FY2025 (v2 output kept in _backup_v2_20261018/)
    log = [r for r in read_csv(RAW / "extract_log.csv") if r["status"] == "ok" and r["code"] in names]
    texts = {(r["fy"], r["code"]): r for r in log}
    print(f"{len(log)} texts, {len(t0)} T0 firms", flush=True)
    toks = {}
    for (fy, code), r in texts.items():
        toks[(fy, code)] = tokens(code, (RAW / "text" / fy / f"{code}.txt").read_text(encoding="utf-8"), names)

    listed = listing_dates(t0)
    SIM.mkdir(parents=True, exist_ok=True)

    # 1. full matrix of each fiscal-year corpus (for later threshold tuning / inspection)
    for fy in sorted({fy for fy, _ in texts}):
        keys = sorted(k for k in texts if k[0] == fy)
        S = cosine(keys, toks)
        codes = [c for _, c in keys]
        pd.DataFrame(np.round(S, 5), index=codes, columns=codes).to_csv(SIM / f"{fy}_matrix.csv",
                                                                          encoding="utf-8")

    # 2. snapshots
    by_code = {}
    for (fy, code), r in texts.items():
        by_code.setdefault(code, []).append((r["announce_date"], fy))
    for v in by_code.values():
        v.sort()
    first = min(r["announce_date"] for r in log)
    dates = {r["announce_date"] for r in log}
    dates |= {d for d in listed.values() if d and d > first}
    dates |= {(date.fromisoformat(r["announce_date"]) + timedelta(days=MAX_AGE_DAYS + 1)).isoformat() for r in log}
    last_upload = max(r["announce_date"] for r in log)
    dates = sorted(d for d in dates if d <= last_upload)

    active, rows, snap_rows, long_rows = {}, [], [], []

    def close(pair, d):
        row = active.pop(pair)
        row["valid_to"] = d
        rows.append(row)

    for d in dates:
        corpus = []
        for code in t0:
            if not listed.get(code) or listed[code] > d:
                continue
            avail = [(ad, fy) for ad, fy in by_code.get(code, []) if ad <= d]
            if not avail:
                continue
            ad, fy = avail[-1]
            if (date.fromisoformat(d) - date.fromisoformat(ad)).days > MAX_AGE_DAYS:
                continue
            corpus.append((fy, code))
        snap_rows.append(dict(snapshot=d, n_corpus=len(corpus), emitted="Y" if len(corpus) >= MIN_CORPUS else "N"))
        if len(corpus) < MIN_CORPUS:
            for pair in list(active):
                close(pair, d)
            continue
        S = cosine(corpus, toks)
        R = ranks(S)
        n = len(corpus)
        iu = np.triu_indices(n, 1)
        codes = [c for _, c in corpus]
        long_rows.append(pd.DataFrame({"snapshot": d, "a": np.array(codes)[iu[0]], "b": np.array(codes)[iu[1]],
                                       "cos": S[iu].astype("float32"), "rank_ab": R[iu].astype("int16"),
                                       "rank_ba": R.T[iu].astype("int16")}))
        current = {}
        for i in range(n):
            for j in np.where(R[i] <= K)[0]:
                a, b = sorted((i, j), key=lambda x: codes[x])
                current[(codes[a], codes[b])] = (a, b)
        for pair in list(active):
            if pair not in current:
                close(pair, d)
        for pair, (a, b) in current.items():
            fa, fb = corpus[a][0], corpus[b][0]
            if pair in active and (active[pair]["_fa"], active[pair]["_fb"]) == (fa, fb):
                continue
            if pair in active:
                close(pair, d)
            ra, rb = texts[(fa, pair[0])], texts[(fb, pair[1])]
            active[pair] = dict(
                src=pair[0], dst=pair[1], src_raw=ra["name"], dst_raw=rb["name"], relation="text_peer",
                directed="N", weight=f"{S[a, b]:.4f}", weight_type="cosine", confidence="D",
                period=max(fa, fb), valid_from=d, valid_to="", source_type="text_similarity",
                source_ref=f"raw/text_peer/text/{fa}/{pair[0]}.txt;raw/text_peer/text/{fb}/{pair[1]}.txt",
                source_page=f"{pair[0]}:p{ra['start_page']}-{ra['end_page']};{pair[1]}:p{rb['start_page']}-{rb['end_page']}",
                snippet="", extracted_by="rule", verified="none",
                notes=(f"rank={R[a, b]}/{R[b, a]} (dst in src's list / src in dst's list); "
                       f"texts={fa}/{fb}; corpus={n}"),
                _fa=fa, _fb=fb)
    rows.extend(active.values())
    rows.sort(key=lambda r: (r["valid_from"], r["src"], r["dst"]))
    for i, r in enumerate(rows, 1):
        r["rel_id"] = f"TXP_{i:06d}"
    OUTDIR.mkdir(parents=True, exist_ok=True)
    with open(OUTDIR / "edges.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    pd.DataFrame(snap_rows).to_csv(SIM / "snapshots.csv", index=False, encoding="utf-8")
    pd.concat(long_rows, ignore_index=True).to_parquet(SIM / "snapshots.parquet", index=False)
    print(f"{len(dates)} snapshots ({sum(s['emitted'] == 'Y' for s in snap_rows)} emitted), "
          f"{len(rows)} edge rows, {len({(r['src'], r['dst']) for r in rows})} distinct pairs", flush=True)


if __name__ == "__main__":
    main()
