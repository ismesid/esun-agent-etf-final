"""Semantic flags for the existing supplier_of edges (edges.csv is read-only; flags go to a side table).

flag                  rule (evidence written to 依據)
customer_consigned    the "supplier" is a downstream brand / end customer of the reporter listed in its raw-material
                      table (客供料 / 指定採購, e.g. 臻鼎 lists Apple), or the disclosure / alias note says 客供, 指定, 代購
distributor_agent     the counterparty is a distributor, agent or trading house (name or alias note: 代理, 經銷, 通路,
                      貿易, 商事, 商社, Trading, Tsusho, Arrow, Avnet, 大聯大, 文曄 ...) or the snippet says it is an agent
license               the snippet mentions 授權, 權利金, license, royalty
intra_group           the two ends are in one group: the counterparty appears in the reporter's affiliates.csv
                      (affiliates section, or crossholding / shareholders with >= 20%, any report year), or the reporter appears in the
                      counterparty's, or the pair is in this layer's related_party_trade edges, or the snippet says
                      子公司, 母公司, 關係企業, 關係人, 內部撥轉, 轉投資
Input : edges.csv, disclosures.csv, ref/alias.csv, nodes.csv (read-only), relations/annual_report/affiliates.csv
Output: relations/annual_report/edge_flags.csv (edge_id, flag, 依據)
"""
import re
from collections import defaultdict

from annual_report_common import OUTDIR, ROOT, read_csv, write_csv

BRANDS = {  # end-product brands / OEM customers that show up as "raw material suppliers" of EMS / PCB / component makers
    "NASDAQ:AAPL": "Apple", "NYSE:HPQ": "HP", "NYSE:DELL": "Dell", "NASDAQ:MSFT": "Microsoft", "NASDAQ:GOOGL": "Google",
    "NASDAQ:AMZN": "Amazon", "NASDAQ:META": "Meta", "NASDAQ:CSCO": "Cisco", "NYSE:HPE": "HPE",
    "NASDAQ:TSLA": "Tesla", "HKEX:0992": "Lenovo", "TSE:7974": "Nintendo",
    # Samsung Electronics / Sony are left out on purpose: they also sell memory / image sensors as components
}
DIST_NAME = re.compile(r"(代理|經銷|通路|貿易|商事|商社|物產|通商|商行|Trading|Tsusho|Shoji|Bussan|Sojitz|Marubeni|Itochu|"
                       r"Mitsubishi Corp|Sumitomo Corp|Mitsui & Co|Kanematsu|Nagase|Inabata|Macnica|Arrow|Avnet|WPG|"
                       r"大聯大|文曄|益登|至上|增你強|全科|崇越|華立|聯強|世平|品佳|詮鼎|友尚|豐藝|威健|擎亞|安馳|精技|"
                       r"Distribut|Agent|Agency)", re.I)
DIST_CODES = {"3702": "大聯大", "3036": "文曄", "3048": "益登", "8112": "至上", "3028": "增你強", "3209": "全科",
              "5434": "崇越", "3010": "華立", "2347": "聯強", "6189": "豐藝", "3033": "威健", "8096": "擎亞",
              "3528": "安馳", "2414": "精技"}
LIC = re.compile(r"(授權|權利金|license|licence|royalt)", re.I)
GRP = re.compile(r"(子公司|母公司|關係企業|關係人|內部撥轉|轉投資|聯屬)")   # not 集團: 「聯電集團」 names a supplier group
CONSIGN = re.compile(r"(客供|客戶提供|客戶指定|指定採購|指定料|代購|consign)", re.I)


def main():
    edges = read_csv(ROOT / "edges.csv")
    disc = {r["disclosure_id"]: r for r in read_csv(ROOT / "disclosures.csv")}
    alias_note = defaultdict(list)
    for r in read_csv(ROOT / "ref" / "alias.csv"):
        if r.get("node_id") and r.get("note"):
            alias_note[r["node_id"]].append(f"{r['raw_name']}：{r['note']}")
    nodes = {r["node_id"]: r for r in read_csv(ROOT / "nodes.csv")}
    aff = defaultdict(dict)       # reporter -> {affiliate_id: evidence}
    for r in read_csv(OUTDIR / "affiliates.csv"):
        pct = max([float(x) for x in (r["持股比例"], r["綜合持股比例"]) if x] or [0])
        # group = listed as a 關係企業, or a holding of at least 20% either way (a 2% shareholder is not a group link)
        if r["affiliate_id"] and (r["section"] == "affiliates" or pct >= 20):
            aff[r["reporter"]].setdefault(
                r["affiliate_id"], f"affiliates.csv：{r['reporter']} FY{r['report_year']} {r['section']} 列 {r['affiliate_raw']}"
                                   + (f"（{r['持股比例']}%）" if r["持股比例"] else "") + f" p{r['page']}")
    rpt = {}   # pairs that appear in this layer's related-party trade schedules (both ends resolved)
    for r in read_csv(OUTDIR / "edges.csv"):
        if r["relation"] == "related_party_trade" and r["src"] and r["dst"]:
            rpt.setdefault(frozenset((r["src"], r["dst"])), f"{r['rel_id']}：{r['src_raw']}→{r['dst_raw']} 列在 {r['period']} 關係人進銷貨附表（{r['notes'][:40]}）")
    out = []
    for e in edges:
        ds = [disc[d] for d in e["disclosure_ids"].split(";") if d in disc]
        reporters = {d["reporter_id"] for d in ds}
        snippets = " / ".join(sorted({d["snippet"] for d in ds}))
        flags = {}
        # which end is the counterparty (the end that is not the reporter)
        for d in ds:
            cp = e["src"] if d["reporter_id"] == e["dst"] else e["dst"]
            rp = d["reporter_id"]
            if d["direction"] == "purchase_supplier" and cp in BRANDS:
                flags.setdefault("customer_consigned", f"{d['disclosure_id']}：{rp} 原料表把 {BRANDS[cp]}（{cp}）列為供應商；"
                                                       f"{BRANDS[cp]} 是終端品牌，較可能是客戶指定／客供料。原文：{d['snippet'][:60]}")
            text = f"{d['snippet']} {d['notes']}"
            if CONSIGN.search(text):
                flags.setdefault("customer_consigned", f"{d['disclosure_id']} 原文：{d['snippet'][:80]}")
            name = f"{d['counterparty_raw']} {nodes.get(cp, {}).get('name', '')} {nodes.get(cp, {}).get('aliases', '')}"
            notes = " ".join(alias_note.get(cp, []))
            if cp in DIST_CODES:
                flags.setdefault("distributor_agent", f"{cp} {DIST_CODES[cp]} 是電子零件通路商")
            elif DIST_NAME.search(name):
                flags.setdefault("distributor_agent", f"{d['disclosure_id']}：對手名稱「{DIST_NAME.search(name).group(0)}」→ {d['counterparty_raw']}")
            elif re.search(r"(代理商|通路商|經銷商|代理)", notes):
                flags.setdefault("distributor_agent", f"ref/alias.csv 註記：{notes[:80]}")
            elif re.search(r"代理", d["snippet"]):
                flags.setdefault("distributor_agent", f"{d['disclosure_id']} 原文：{d['snippet'][:80]}")
            if LIC.search(text):
                flags.setdefault("license", f"{d['disclosure_id']} 原文：{d['snippet'][:80]}")
            if frozenset((e["src"], e["dst"])) in rpt:
                flags.setdefault("intra_group", rpt[frozenset((e["src"], e["dst"]))])
            if cp in aff.get(rp, {}):
                flags.setdefault("intra_group", aff[rp][cp])
            elif rp in aff.get(cp, {}):
                flags.setdefault("intra_group", aff[cp][rp])
            elif GRP.search(d["snippet"]):
                m = GRP.search(d["snippet"])
                flags.setdefault("intra_group", f"{d['disclosure_id']} 原文含「{m.group(0)}」：{d['snippet'][:80]}")
        for f, why in sorted(flags.items()):
            out.append({"edge_id": e["edge_id"], "src": e["src"], "dst": e["dst"], "report_year": e["report_year"],
                        "flag": f, "依據": why})
    write_csv(OUTDIR / "edge_flags.csv", out, ["edge_id", "src", "dst", "report_year", "flag", "依據"])
    import collections
    print("edges", len(edges), "flag rows", len(out), collections.Counter(r["flag"] for r in out))
    print("distinct edges flagged", len({r["edge_id"] for r in out}))


if __name__ == "__main__":
    main()
