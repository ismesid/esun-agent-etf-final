"""整合步驟 1：節點。新節點另存到 integration/，不改 nodes.csv。

產出
- nodes_added.csv     欄位與 nodes.csv 完全相同，可直接接在 nodes.csv 後面
- nodes_added_meta.csv  每個新節點的來源（origin）、端點數、被併入的寫法數
- name_resolution.csv   具名端點的原文 → node_id 對照（含解析不到的匿名代號與集合體）
- node_links.csv        節點之間的連結（舊代號換新代號、改名、子公司→上市母公司候選），不寫進 nodes.same_as

三類新節點
1. dangling_code：來源邊已經用了、但 nodes.csv 沒有的台灣代號（多數在 ref/name_dict.csv）。
2. counterparty_cluster：沒有 node_id 的具名相對人，依正規化名稱併成一個實體，id 為 cpty_<slug>。
3. listed_parent：相對人的上市母公司候選（node_links 指向的對象），nodes.csv 沒有才新增。
"""
from __future__ import annotations

import hashlib
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import NAME_SOURCES, OUT, ROOT, SOURCES, load_relation_edges, norm, read  # noqa: E402

# ---- 匿名／集合體判斷（只針對沒有 node_id 的原文）----
ANON = re.compile(r"^[甲乙丙丁戊己庚辛壬癸][\s公客廠供]|[甲乙丙丁戊己庚辛壬癸]客戶|[甲乙丙丁戊己庚辛壬癸]公司|[甲乙丙丁戊己庚辛壬癸]廠|"
                  r"客戶\s*[A-ZＡ-Ｚ甲乙丙]|[A-Z]\s*客戶|供應商\s*[A-Z甲乙丙]|廠商\s*[A-Z甲乙丙]|^[A-Z]\s*公司$|"
                  r"^(Customer|Supplier|Client|Vendor)\s+[A-Z]\b|^[A-Za-z]{1,2}$")
FOOT = re.compile(r"^(.+?)[（(]\s*=\s*(.+?)\s*[）)]$")  # 「甲公司（=艾科索股份有限公司）」：代號後面附了真名
POOLED = re.compile(r"等[一二三四五六七八九十0-9]+\s*家|聯貸|及其他|其他|各家銀行|銀行團|匿名|未揭露|員工|個人|自然人|政府機關|^政府$")
# 「A 公司及 B 公司」這類一格寫了兩方以上的原文：不是單一實體，不建節點、端點留空
MULTI = re.compile(r"(公司|Ltd\.?|Inc\.?|Corp\.?|Corporation|Limited|Co\.|GmbH|S\.A\.|N\.V\.|B\.V\.)\s*(及|和|與|and|、|；|;)\s*[A-Za-z一-鿿]", re.I)

# ---- 子公司→上市母公司候選。前 23 列沿用 mops_material_build.py 的 SUGGEST，後 7 列是整合層補的 ----
# (pattern, 母公司 node_id, 名稱, 英文名, 國家)；pattern 以 re.I 比對，不確定的字用字界收緊
PARENTS = [
    (r"愛德萬|Advantest", "TSE:6857", "愛德萬測試", "Advantest", "JP"),
    (r"Teradyne|泰瑞達", "NASDAQ:TER", "泰瑞達", "Teradyne", "US"),
    (r"愛立信|Ericsson", "NASDAQ:ERIC", "愛立信", "Ericsson", "SE"),
    (r"Nokia|諾基亞", "NYSE:NOK", "諾基亞", "Nokia", "FI"),
    (r"Tokyo Electron|東京威力", "TSE:8035", "東京威力科創", "Tokyo Electron", "JP"),
    (r"\bDISCO\b|迪思科", "TSE:6146", "DISCO", "DISCO Corp", "JP"),
    (r"Kulicke", "NASDAQ:KLIC", "庫力索法", "Kulicke & Soffa", "US"),
    (r"^(?!.*(SOLAR|巨茂)).*(Applied Materials|美商應用材料|台灣應用材料)", "NASDAQ:AMAT", "應用材料", "Applied Materials", "US"),
    (r"^TOWA\b", "TSE:6315", "TOWA", "TOWA Corp", "JP"),
    (r"HANMI", "KRX:042700", "韓美半導體", "Hanmi Semiconductor", "KR"),
    (r"東京精密|ACCRETECH", "TSE:7729", "東京精密", "Tokyo Seimitsu", "JP"),
    (r"Boeing|波音", "NYSE:BA", "波音", "Boeing", "US"),
    (r"Airbus|空中巴士", "EPA:AIR", "空中巴士", "Airbus", "FR"),
    (r"Marubeni|丸紅", "TSE:8002", "丸紅", "Marubeni", "JP"),
    (r"Sumitomo Corporation|住友商事", "TSE:8053", "住友商事", "Sumitomo Corp", "JP"),
    (r"Hitachi|日立", "TSE:6501", "日立製作所", "Hitachi", "JP"),
    (r"ASM Pacific|ASMPT", "HKEX:0522", "ASM太平洋", "ASM Pacific Technology", "HK"),
    (r"\bSCREEN (Semiconductor|Holdings)|迪恩士", "TSE:7735", "SCREEN控股", "SCREEN Holdings", "JP"),
    (r"Samsung Heavy|三星重工", "KRX:010140", "三星重工", "Samsung Heavy Industries", "KR"),
    (r"Hyundai Heavy|現代重工", "KRX:329180", "HD現代重工", "HD Hyundai Heavy Industries", "KR"),
    (r"Siemens|西門子", "ETR:SIE", "西門子", "Siemens", "DE"),
    (r"\bCisco\b|思科系統|^思科", "NASDAQ:CSCO", "思科", "Cisco", "US"),
    (r"Entegris|英特格", "NASDAQ:ENTG", "英特格", "Entegris", "US"),
    # 整合層補的：母公司多半已在 nodes.csv，只建連結
    (r"Lam Research|科林研發", "NASDAQ:LRCX", "科林研發", "Lam Research", "US"),
    (r"\bKLA\b|Tencor|科磊", "NASDAQ:KLAC", "科磊", "KLA Corp", "US"),
    (r"\bASML\b|艾司摩爾", "NASDAQ:ASML", "艾司摩爾", "ASML", "NL"),
    (r"\bDell\b|戴爾", "NYSE:DELL", "戴爾", "Dell Technologies", "US"),
    (r"HP Inc|Hewlett[- ]Packard|惠普", "NYSE:HPQ", "惠普", "HP Inc", "US"),
    (r"Lenovo|聯想(?!控股)", "HKEX:0992", "聯想集團", "Lenovo Group", "HK"),  # 聯想控股是另一家公司
    (r"Ebara|荏原", "TSE:6361", "荏原製作所", "Ebara Corp", "JP"),
]
PARENT_RX = [(re.compile(p, re.I), *rest) for p, *rest in PARENTS]
# 寫的是母公司本身才直接對到母公司；帶這些字的多半是各地子公司（「科磊股份有限公司」「Kulicke & Soffa Pte」），只建候選連結
SUB_TELLS = re.compile(r"Pte|Sdn|Taiwan|台灣|台湾|臺灣|股份有限公司|\(股\)|（股）|株式|Hong Kong|香港|Singapore|新加坡|Asia|Japan|Korea|"
                       r"Shanghai|上海|Europe|USA|America|Branch|分公司", re.I)
# nodes.csv 既有別名裡已知對錯的：SYNNEX Corp（美國）不是聯強（2347），讓它走 cluster
ALIAS_DENY = {"synnexcorp", "synnex"}

NODE_COLS = ["node_id", "name", "aliases", "ticker", "market", "country", "listed", "in_pool", "pool_tier", "graph_tier", "layer", "same_as"]
CJK = re.compile(r"[一-鿿]")


def slug(name: str) -> str:
    s = norm(name)
    if CJK.search(s):
        return re.sub(r"[^\w一-鿿]", "", s)[:40]
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", s)).strip("_")[:60]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    nodes = read(ROOT / "nodes.csv")
    have = set(nodes.node_id)
    nd = read(ROOT / "ref" / "name_dict.csv").set_index("code")
    nd = nd[~nd.index.duplicated()]
    E = load_relation_edges()

    # ---- 1. dangling_code ----
    seen = defaultdict(Counter)  # id -> 原文計數
    for side, raw in (("src", "src_raw"), ("dst", "dst_raw")):
        x = E[(E[side] != "") & (~E[side].isin(have))]
        for i, r in zip(x[side], x[raw]):
            seen[i][r] += 1
    new_rows, meta = [], []
    for code in sorted(seen):
        if code in nd.index:
            d = nd.loc[code]
            name, aliases, market, listed = d.name_short, ";".join(a for a in (d.name_full, d.name_en_short) if a), d.market, "Y"
        else:
            raws = [r for r, _ in seen[code].most_common() if r and r != code]
            name, aliases, market, listed = (raws[0] if raws else code), ";".join(raws[1:4]), "", "N"
        new_rows.append(dict(node_id=code, name=name, aliases=aliases, ticker=code, market=market, country="TW", listed=listed,
                             in_pool="N", pool_tier="", graph_tier="T1", layer="", same_as=""))
        meta.append(dict(node_id=code, origin="dangling_code", n_raw_variants=len(seen[code]), n_endpoints=sum(seen[code].values()), sources=""))
    dangling = {r["node_id"]: r for r in new_rows}

    # ---- 2. 具名端點 ----
    ends = []  # (source, raw)
    for s in NAME_SOURCES:
        e = E[E.source == s]
        for side, raw in (("src", "src_raw"), ("dst", "dst_raw")):
            ends += [(s, r) for r in e.loc[e[side] == "", raw]]
    cnt = Counter(r for _, r in ends)
    srcs = defaultdict(set)
    for s, r in ends:
        srcs[r].add(s)

    # 既有節點的名稱索引（節點表 > 年報人工對照 > 字典簡稱／全名）
    idx: dict[str, str] = {}
    for r in nodes.itertuples():
        for nm in [r.name] + [a for a in r.aliases.split(";") if a]:
            idx.setdefault(norm(nm), r.node_id)
    for r in read(ROOT / "relations" / "annual_report" / "name_map.csv").itertuples():
        if r.node_id and r.node_id != "":
            idx.setdefault(norm(r.raw_name), r.node_id)
    for code, d in nd.iterrows():
        for nm in (d.name_short, d.name_full):
            if nm:
                idx.setdefault(norm(nm), code)

    res_rows = []  # raw, norm, cls, key, node_id, method
    clusters: dict[str, list[str]] = defaultdict(list)  # key -> raws
    parent_of: dict[str, tuple] = {}  # key -> (母公司 id, 名稱, 英文名, 國家)
    parent_info: dict[str, tuple] = {}  # 母公司 id -> (名稱, 英文名, 國家)，含「直接對到母公司」的
    for raw in sorted(cnt):
        use, how = raw, "cluster"
        m = FOOT.match(raw)
        if m and ANON.search(m.group(1)):
            use, how = m.group(2), "footnote"
        elif ANON.search(raw):
            res_rows.append((raw, norm(raw), "anon", "", "", "none")); continue
        elif POOLED.search(raw):
            res_rows.append((raw, norm(raw), "pooled", "", "", "none")); continue
        elif MULTI.search(raw):
            res_rows.append((raw, norm(raw), "multi", "", "", "none")); continue
        k = norm(use)
        if k in idx and k not in ALIAS_DENY:
            res_rows.append((raw, k, "entity", k, idx[k], "dict" if how == "cluster" else "footnote+dict")); continue
        par = next(((pid, *rest) for rx, pid, *rest in PARENT_RX if rx.search(use)), None)
        if par and k in {norm(par[1]), norm(par[2])} and not SUB_TELLS.search(use):  # 寫的就是母公司本身（「Lenovo Group」）
            parent_info[par[0]] = par[1:]
            res_rows.append((raw, k, "entity", k, par[0], "parent_name")); continue
        clusters[k].append(raw)
        if par:
            parent_of[k] = par
        if how == "footnote":
            res_rows.append((raw, k, "anon_footnote", k, "", "footnote+cluster"))
        else:
            res_rows.append((raw, k, "entity", k, "", "cluster"))

    # 指派 cluster id（slug 撞名的兩邊都加雜湊尾碼，結果與資料順序無關）
    by_slug = defaultdict(list)
    for k in clusters:
        by_slug[slug(k) or "x"].append(k)
    cid: dict[str, str] = {}
    for sl, ks in by_slug.items():
        for k in ks:
            cid[k] = f"cpty_{sl}" if len(ks) == 1 else f"cpty_{sl}_{hashlib.md5(k.encode()).hexdigest()[:6]}"
    cnode = {}
    for k, raws in clusters.items():
        c = Counter()
        for r in set(raws):
            c[r] = cnt[r]
        ordered = [r for r, _ in sorted(c.items(), key=lambda t: (-t[1], t[0]))]
        name = ordered[0]
        m = FOOT.match(name)
        if m and ANON.search(m.group(1)):
            name = m.group(2)
        alias = [r for r in ordered[1:] if r != name][:10]
        tier = "T1" if CJK.search(name) else "T2"
        cnode[k] = dict(node_id=cid[k], name=name, aliases=";".join(alias), ticker="", market="", country="unknown", listed="unknown",
                        in_pool="N", pool_tier="", graph_tier=tier, layer="", same_as="")
        meta.append(dict(node_id=cid[k], origin="counterparty_cluster", n_raw_variants=len(set(raws)),
                         n_endpoints=sum(cnt[r] for r in set(raws)), sources=";".join(sorted(set().union(*[srcs[r] for r in set(raws)])))))
        new_rows.append(cnode[k])

    # ---- 3. listed_parent 與 node_links ----
    links = []
    for k, (pid, pname, pen, pcountry) in sorted(parent_of.items()):
        links.append(dict(node_id=cid[k], linked_id=pid, kind="parent_candidate", method="regex", confidence="low",
                          evidence=f"名稱樣式比對（{pname}）；{len(set(clusters[k]))} 種寫法，如 {sorted(set(clusters[k]))[0]}"))
        parent_info[pid] = (pname, pen, pcountry)
    for pid, (pname, pen, pcountry) in sorted(parent_info.items()):
        if pid not in have:
            exch, tk = pid.split(":")
            new_rows.append(dict(node_id=pid, name=pname, aliases=pen, ticker=tk, market=exch, country=pcountry, listed="Y",
                                 in_pool="N", pool_tier="", graph_tier="T2", layer="", same_as=""))
            meta.append(dict(node_id=pid, origin="listed_parent", n_raw_variants=0, n_endpoints=0, sources=""))
    # 既有候選：group 的 same_as_candidates（改制換代號、改名）
    for r in read(ROOT / "relations" / "group" / "same_as_candidates.csv").itertuples():
        links.append(dict(node_id=r.node_id, linked_id=r.same_as, kind=r.kind, method="source_candidate", confidence=r.confidence,
                          evidence=r.evidence[:200]))

    # ---- 4. 解析對照：cluster 的 node_id 補上 ----
    resolved = []
    for raw, k, cls, key, nid, method in res_rows:
        if key and not nid:
            nid = cid[key]
        resolved.append(dict(raw=raw, norm=k, cls=cls, node_id=nid, method=method, n_endpoints=cnt[raw], sources=";".join(sorted(srcs[raw]))))

    pd.DataFrame(new_rows, columns=NODE_COLS).sort_values("node_id").to_csv(OUT / "nodes_added.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(meta).sort_values("node_id").to_csv(OUT / "nodes_added_meta.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(resolved).to_csv(OUT / "name_resolution.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(links).to_csv(OUT / "node_links.csv", index=False, encoding="utf-8-sig")

    na = pd.DataFrame(new_rows)
    r = pd.DataFrame(resolved)
    print(f"nodes_added: {len(na)}  (dangling_code {len(dangling)}, counterparty_cluster {len(cnode)}, "
          f"listed_parent {sum(1 for m in meta if m['origin'] == 'listed_parent')})")
    print("id 重複：", int(na.node_id.duplicated().sum()), "| 與 nodes.csv 重複：", int(na.node_id.isin(have).sum()))
    print("name_resolution：", len(r), "個原文；類型", r.cls.value_counts().to_dict())
    print("  方法", r.method.value_counts().to_dict())
    print("  解析到 node_id 的端點", int(r[r.node_id != ""].n_endpoints.sum()), "/", int(r.n_endpoints.sum()))
    print("node_links：", len(links), pd.DataFrame(links).kind.value_counts().to_dict())


if __name__ == "__main__":
    main()
