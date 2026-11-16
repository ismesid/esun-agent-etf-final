"""Compile cached MOPS lists into announcements.csv and pre-filter by subject (主旨).

  python mops_material_prefilter.py

Outputs (raw/mops_material/):
  announcements.csv  every listed announcement (T0 + T1 + predecessors), 2013–2024
  candidates.csv     announcements whose subject may name a counterparty, with category & priority
  prefilter_counts.csv  rows per category (for README)

Rules run on the subject only, in this order: EXCLUDE (routine items that never name a
counterparty) wins over everything; then the first matching category below is taken.
The list API carries no 符合條款; the clause is read later from the detail and reported, not used to filter.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mops_material_common import RAW, ROOT, load_nodes, roc_to_iso, target_companies  # noqa: E402

# Routine announcements: no transaction counterparty (dividends, meetings, earnings, personnel …).
EXCLUDE = re.compile(
    r"法人說明會|法說會|投資人會議|發表會|研討會|論壇|Conference|Forum|Corporate Day|CEO Week|財務報告|財務報表|股東常會|股東臨時會|"
    r"股東會|股東週年|股利|除息|除權|基準日|停止過戶|營業收入|營收|自結|自行結算|盈餘分派|虧損|"
    r"董事|監察人|審計委員|薪資報酬|薪酬委員|經理人|發言人|稽核主管|會計主管|財務主管|治理主管|資訊安全長|"
    r"總經理|執行長|異動|辭任|澄清|報導|報載|媒體報|媒體.{0,6}(?:消息|揣測)|地震|颱風|豪雨|疫情|章程|庫藏股|買回本公司股份|"
    r"捐贈|罰鍰|處分書|核處|裁罰|糾正|警告|公開發行|上市|上櫃|掛牌|承諾事項|股務|轉換公司債.*轉換|"
    r"轉換價格|存儲專戶|代收股款|催繳|現金增資發行新股|發行新股|增資基準|減資|股東名簿|會計師|"
    r"內部控制|財務預測|信用評等|評等|股價異常|注意交易|處置|重大事項說明|說明會|面額|股票.*暫停|財報|"
    r"負債比率|流動比率|盈餘分配|授權發行新股|股東會授權",
)

SECURITIES = re.compile(
    r"公司債|金融債|次順位|債券|債權|基金|受益憑證|受益證券|ETF|指數股票|票券|國庫券|公債|附買回|附條件|"
    r"定存|存款|貨幣市場|結構型|有價證券|私募股權|對沖|Fund|FUND|L\.?P\.?\b|SCSp|Partners|PARTNERS|"
    r"不動產投資信託|REIT|Capital|Infrastructure|股票|普通股|特別股|海外存託|存託憑證|理財|證券(?!股份)|商業本票|"
    r"授信資產|不良債權|放款",
)

# (category, regex) – first match wins; order puts the most specific transaction types first.
CATEGORIES: list[tuple[str, re.Pattern]] = [
    ("loan", re.compile(r"資金貸與|貸與|融通資金")),
    ("guarantee", re.compile(r"背書|保證")),
    ("termination", re.compile(r"終止|解除|解約|取消.*(合約|契約|合作|交易|授權|聯盟|合資)|停止.*合作")),
    ("license", re.compile(r"授權|技術移轉|技轉|權利金|專利.*(讓與|出售|取得|買賣)")),
    ("jv", re.compile(r"合資|共同投資|共同出資|合組|合夥|新設.*公司|成立.*公司|參與.*(增資|設立|投資)")),
    ("alliance", re.compile(r"策略聯盟|策略合作|策略夥伴|結盟|合作|夥伴|聯合開發|共同開發|備忘錄|MOU|意向書|LOI")),
    ("mna", re.compile(r"合併|收購|分割|股份轉換|公開收購|受讓|讓與|營業.*讓")),
    ("contract", re.compile(r"合約|契約|簽約|簽訂|簽署|訂單|採購|決標|得標|發包|委託|委任|統包|承攬|議約|"
                            r"購電|供應|供貨|長約|協議|承製|代工|標案|標租|標售|招標")),
    ("asset", re.compile(r"取得|處分|購置|購入|購買|買入|出售|賣出|出租|承租|租賃|租用|讓售|買賣|使用權|"
                         r"機器設備|設備|廠房|土地|不動產|房地|建物|工程")),
]

REAL_ESTATE = re.compile(r"土地|廠房|不動產|房地|建物|大樓|使用權資產|辦公|營造|新建工程|建築|廠辦|房屋|地上權")
EQUITY = re.compile(r"股權|股份(?!有限)|普通股|特別股|出資額|增資|轉投資")
# "富邦金控代子公司富邦人壽公告…" / "本公司代子公司…公告…": the filer prefix says nothing about the object.
FILER_PREFIX = re.compile(r"^.{0,30}?代(?:重要)?子公司.{0,60}?公告")


def core(subject: str) -> str:
    return FILER_PREFIX.sub("", subject)


def compile_announcements() -> pd.DataFrame:
    rows = []
    # One pass over every cached list file; keep only queried target codes.
    want = {c: n for c, n in target_companies("T0") + target_companies("T1")}
    tier = {c: "T0" for c, _ in target_companies("T0")} | {c: "T1" for c, _ in target_companies("T1")}
    for p in sorted((RAW / "http" / "t05st01").glob("*/*.json")):
        env = json.loads(p.read_text(encoding="utf-8"))
        code = env["body"]["companyId"]
        if code not in want or env["payload"].get("code") != 200:
            continue
        res = env["payload"]["result"]
        for r in res["data"]:
            prm = r[5]["parameters"]
            rows.append(dict(
                company_id=prm["companyId"], node_id=want[code], tier=tier[code],
                company_name=r[1].strip(), market_kind=prm["marketKind"], market_name=res.get("marketName", ""),
                date=roc_to_iso(r[2]), time=r[3].strip(), subject=re.sub(r"\s*\r?\n\s*", "", r[4]).strip(),
                enter_date=prm["enterDate"], serial=str(prm["serialNumber"]),
                list_ref=str(p.relative_to(ROOT)).replace("\\", "/")))
    df = pd.DataFrame(rows)
    df = df.drop_duplicates(["company_id", "enter_date", "serial"]).sort_values(["company_id", "date", "time"])
    return df[(df.date >= "2013-01-01") & (df.date <= "2024-12-31")]


def classify(subject: str) -> tuple[str, str]:
    """Return (category, object_class). category '' = not a candidate."""
    # "董事會決議／通過／核准…" is how many transaction notices start; it is not a personnel item.
    if EXCLUDE.search(re.sub(r"董事會(?:決議|通過|核准|決定|追認)?", "", subject)):
        # The exclusion list holds routine words; a few transaction subjects contain them
        # (e.g. "…異動…簽訂合約"), so transaction verbs that are unambiguous override it.
        if not re.search(r"資金貸與|背書保證|簽訂|簽署|策略聯盟|合資|授權|決標|得標|訂單|採購案|購置|"
                         r"處分.{0,12}(?:股權|股份|普通股|資產|設備|土地|廠房)", subject):
            return "", ""
    c = core(subject)
    for cat, rx in CATEGORIES:
        if rx.search(subject):
            obj = ("securities" if SECURITIES.search(c) and not REAL_ESTATE.search(c)
                   else "real_estate" if REAL_ESTATE.search(c)
                   else "equity" if EQUITY.search(c) else "other")
            return cat, obj
    return "", ""


def zero_edge_names(zero_edge: set[str]) -> list[tuple[str, re.Pattern]]:
    """Names of zero-edge T0 nodes (short name + full name without 股份有限公司) for subject matching."""
    nodes = load_nodes()
    nd = pd.read_csv(ROOT / "ref" / "name_dict.csv", dtype=str, keep_default_na=False)
    full = dict(zip(nd.code, nd.name_full))
    out = []
    for r in nodes[nodes.node_id.isin(zero_edge)].itertuples():
        names = {r.name, re.sub(r"(股份有限公司|有限公司)$", "", full.get(r.node_id, ""))}
        names = {re.sub(r"-KY$", "", n) for n in names if len(re.sub(r"-KY$", "", n)) >= 2}
        out.append((r.node_id, re.compile("|".join(sorted(map(re.escape, names), key=len, reverse=True)))))
    return out


def mentioned(subject: str, filer_node: str, pats: list[tuple[str, re.Pattern]]) -> str:
    hits = [nid for nid, rx in pats if nid != filer_node and rx.search(subject)]
    return ";".join(hits)


FINANCIAL = re.compile(r"28\d\d|5880|5876|5871|6023")


def priority(row, zero_edge: set[str]) -> int:
    """Detail fetch order (lower first):
    1 zero-edge non-financial T0: transactions / equipment, and any subject naming a zero-edge T0
    2 zero-edge financial T0: contracts, alliances, JV, M&A, licences (their asset notices are portfolio items)
    3 other T0: transactions / equipment (round-robin inside, see fetch.py)
    4 T1 transactions;  5 loans/guarantees (intra-group), real estate, equity;  6–8 securities
    +10 when the subject already names the counterparty (detail only adds the amount)."""
    if row.mentions_zero_edge and row.object_class != "securities":
        return 1
    core = row.category in {"contract", "alliance", "license", "jv", "termination", "mna"}
    if row.tier == "T0":
        zero = row.node_id in zero_edge
        fin = bool(FINANCIAL.fullmatch(row.node_id))
        if row.object_class == "securities":
            return 6 if zero else 7
        if row.category in ("loan", "guarantee"):                  # almost always intra-group
            return 5
        if zero and not fin and (core or row.object_class == "other"):
            return 1
        if zero and fin and core and row.object_class != "real_estate":
            return 2
        if not zero and (core or row.object_class == "other"):
            return 3
        return 5                                                   # real estate / equity / financial assets
    if row.object_class == "securities":                           # T1
        return 8
    return 4 if (core or row.object_class == "other") and row.category not in ("loan", "guarantee") else 5


def main() -> None:
    ann = compile_announcements()
    ann.to_csv(RAW / "announcements.csv", index=False, encoding="utf-8-sig")
    cls = ann.subject.map(classify)
    ann["category"], ann["object_class"] = [c for c, _ in cls], [o for _, o in cls]
    nodes = load_nodes()
    edges = pd.read_csv(ROOT / "edges.csv", dtype=str, keep_default_na=False)
    t0 = set(nodes.loc[nodes.graph_tier == "T0", "node_id"])
    zero_edge = t0 - set(edges.src) - set(edges.dst)
    pats = zero_edge_names(zero_edge)
    ann["mentions_zero_edge"] = [mentioned(s, n, pats) for s, n in zip(ann.subject, ann.node_id)]
    # A subject naming a zero-edge T0 is a candidate even without a transaction keyword,
    # unless it is a routine item (EXCLUDE) — e.g. "與南亞科技簽訂…" filed by another company.
    rescue = (ann.category == "") & (ann.mentions_zero_edge != "") & ~ann.subject.str.contains(EXCLUDE)
    ann.loc[rescue, "category"], ann.loc[rescue, "object_class"] = "mention", "other"
    cand = ann[ann.category != ""].copy()
    cand["priority"] = [priority(r, zero_edge) for r in cand.itertuples()]
    # If the subject already names the counterparty (e.g. "取得帆宣系統科技股份有限公司供營業用之廠務設備"),
    # the detail only adds the amount: outside priority 1, fetch those last.
    from mops_material_extract import subject_party
    sp = [subject_party({"subject": s}) for s in cand.subject]
    cand["subject_names_party"] = ["Y" if x else "" for x in sp]
    intra = pd.Series([bool(x) and x[0]["intra_group"] == "Y" for x in sp], index=cand.index)
    late = (cand.subject_names_party == "Y") & ((cand.priority > 1) | intra)
    cand.loc[late, "priority"] = cand.loc[late, "priority"] + 10
    cand["fetch"] = "Y"
    cand.to_csv(RAW / "candidates.csv", index=False, encoding="utf-8-sig")
    counts = (cand.groupby(["tier", "category", "object_class"]).size().rename("n").reset_index())
    counts.to_csv(RAW / "prefilter_counts.csv", index=False, encoding="utf-8-sig")
    print(f"announcements={len(ann)} candidates={len(cand)} companies={ann.company_id.nunique()}")
    print(cand.groupby(["category", "object_class"]).size().unstack(fill_value=0))
    print(cand.priority.value_counts().sort_index())


if __name__ == "__main__":
    main()
