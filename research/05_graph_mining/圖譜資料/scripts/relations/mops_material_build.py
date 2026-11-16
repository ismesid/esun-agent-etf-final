"""Build relations/mops_material/edges.csv (+ terminations.csv, coverage.csv) from extracted parties.

  python mops_material_build.py

Inputs (raw/mops_material/): details.jsonl, extract_rule.jsonl, llm/out/batch_*.jsonl, rel_id_registry.csv
Every row is a `contract`; rows that are clearly a supply/purchase also get a `supplier_of` row.
rel_id is stable across re-runs (registry keyed by announcement id + party + relation).
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mops_material_common import OUT, RAW, ROOT, YEARS, load_nodes  # noqa: E402
from mops_material_extract import subject_party  # noqa: E402

EXTRACTOR_LLM = "llm:claude-sonnet-5-5"
COLUMNS = ["rel_id", "src", "dst", "src_raw", "dst_raw", "relation", "directed", "weight", "weight_type",
           "confidence", "period", "valid_from", "valid_to", "source_type", "source_ref", "source_page",
           "snippet", "extracted_by", "verified", "notes"]

# ---------------------------------------------------------------- name resolution
SUFFIX = re.compile(r"(股份有限公司|有限公司|\(股\)公司|（股）公司|股份公司|公司|台灣分公司|臺灣分公司|分公司)$")
EN_SUFFIX = re.compile(r"\b(co|company|corp|corporation|inc|incorporated|ltd|limited|plc|llc|gmbh|ag|sa|nv|bv|"
                       r"pte|kk|holdings?|group|taiwan branch|branch)\b")

# Taiwan / regional subsidiaries of listed foreign groups -> parent node (resolved_via=parent in notes).
# Only names whose parent node exists in nodes.csv are kept at load time.
PARENT_ALIAS = {
    "台灣艾司摩爾科技": "NASDAQ:ASML", "艾司摩爾": "NASDAQ:ASML", "asml netherlands": "NASDAQ:ASML",
    "台灣應用材料": "NASDAQ:AMAT", "applied materials south east asia": "NASDAQ:AMAT", "應用材料": "NASDAQ:AMAT",
    "台灣東京威力科創": "TSE:8035", "東京威力科創": "TSE:8035", "tokyo electron": "TSE:8035",
    "台灣科林研發": "NASDAQ:LRCX", "科林研發": "NASDAQ:LRCX", "lam research": "NASDAQ:LRCX",
    "美商科磊": "NASDAQ:KLAC", "台灣科磊": "NASDAQ:KLAC", "kla": "NASDAQ:KLAC", "kla-tencor": "NASDAQ:KLAC",
    "台灣愛德萬測試": "TSE:6857", "advantest": "TSE:6857", "台灣日立先端科技": "TSE:8036",
    "台灣迪恩士": "TSE:7735", "screen semiconductor solutions": "TSE:7735",
}


# Listed foreign parents of frequent unresolved counterparties — a suggestion for the integration step
# (not used for resolution, not verified ticker by ticker).
SUGGEST = [
    (r"愛德萬|Advantest", "TSE:6857"), (r"Teradyne|泰瑞達", "NASDAQ:TER"), (r"愛立信|Ericsson", "NASDAQ:ERIC"),
    (r"Nokia|諾基亞", "NYSE:NOK"), (r"Tokyo Electron|東京威力", "TSE:8035"), (r"DISCO|迪思科", "TSE:6146"),
    (r"Kulicke|KULICKE", "NASDAQ:KLIC"), (r"Applied Materials|應用材料", "NASDAQ:AMAT"), (r"^TOWA", "TSE:6315"),
    (r"HANMI|Hanmi", "KRX:042700"), (r"東京精密|ACCRETECH", "TSE:7729"), (r"Boeing|波音", "NYSE:BA"),
    (r"Airbus|空中巴士", "EPA:AIR"), (r"Marubeni|丸紅", "TSE:8002"), (r"Sumitomo Corporation|住友商事", "TSE:8053"),
    (r"Hitachi|日立", "TSE:6501"), (r"ASM Pacific|ASMPT", "HKEX:0522"), (r"Screen|迪恩士", "TSE:7735"),
    (r"Samsung Heavy|三星重工", "KRX:010140"), (r"Hyundai Heavy|現代重工", "KRX:329180"),
    (r"Imabari|今治", ""), (r"Siemens|西門子", "ETR:SIE"), (r"Cisco|思科", "NASDAQ:CSCO"),
    (r"Huawei|華為", ""), (r"Entegris|英特格", "NASDAQ:ENTG"),
]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").strip()
    s = s.replace("臺", "台").replace("　", "").replace(" ", "")
    s = re.sub(r"[「」『』\"'“”]", "", s)
    for _ in range(2):
        s = SUFFIX.sub("", s)
    return s


def norm_en(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[.,&/\-]", " ", s)
    for _ in range(3):
        s = EN_SUFFIX.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


class Resolver:
    def __init__(self) -> None:
        nodes = load_nodes()
        nd = pd.read_csv(ROOT / "ref" / "name_dict.csv", dtype=str, keep_default_na=False)
        al = pd.read_csv(ROOT / "ref" / "alias.csv", dtype=str, keep_default_na=False)
        self.node_ids = set(nodes.node_id)
        self.zh: dict[str, str] = {}
        self.en: dict[str, str] = {}
        self.how: dict[str, str] = {}

        def add(name: str, nid: str, how: str) -> None:
            if not name or not nid:
                return
            k = norm(name)
            if re.search(r"[一-鿿]", name):
                if len(k) >= 2:
                    self.zh.setdefault(k, nid)
                    self.how.setdefault("zh:" + k, how)
            else:
                e = norm_en(name)
                if len(e) >= 3:
                    self.en.setdefault(e, nid)
                    self.how.setdefault("en:" + e, how)

        for r in nd.itertuples():
            add(r.name_full, r.code, "name_dict")
            add(r.name_short, r.code, "name_dict")
            add(r.name_en_short, r.code, "name_dict")
        for r in nodes.itertuples():
            add(r.name, r.node_id, "nodes")
            for paren in re.findall(r"[（(](.*?)[)）]", r.name):
                add(paren, r.node_id, "nodes")
            add(re.sub(r"\s*[（(].*?[)）]", "", r.name), r.node_id, "nodes")
            for a in r.aliases.split(";"):
                add(a.strip(), r.node_id, "nodes")
        for r in al.itertuples():
            if r.node_id in self.node_ids or re.fullmatch(r"\d{4,6}", r.node_id):
                add(r.raw_name, r.node_id, "alias")
        for k, nid in PARENT_ALIAS.items():
            if nid in self.node_ids:
                add(k, nid, "parent")
        self.listed = set(nd.code)
        src = pd.read_csv(ROOT / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
        self.priced = set(src.loc[src.price_source != "none", "node_id"]) | self.listed

    def resolve(self, raw: str) -> tuple[str, str]:
        if not raw:
            return "", ""
        if re.search(r"[一-鿿]", raw):
            k = norm(raw)
            if k in self.zh:
                return self.zh[k], self.how["zh:" + k]
            k2 = re.sub(r"^(台灣|美商|日商|韓商|英屬維京群島商|英屬開曼群島商|開曼群島商|新加坡商|香港商|荷蘭商|德商|瑞士商)", "", k)
            if k2 != k and k2 in self.zh:
                return self.zh[k2], self.how["zh:" + k2] + "+prefix"
            m = re.match(r"^(.+?)[（(]([A-Za-z].+?)[)）]$", raw.strip())
            if m:
                return self.resolve(m.group(2))
            return "", ""
        e = norm_en(raw)
        if e in self.en:
            return self.en[e], self.how["en:" + e]
        return "", ""


# ---------------------------------------------------------------- classification of rule rows
SECUR = re.compile(r"公司債|金融債|債券|基金|受益憑證|受益證券|ETF|票券|國庫券|公債|附買回|理財|有限合夥|私募股權|"
                   r"對沖|Fund|FUND|L\.?P\.?\b|SCSp|不動產投資信託|結構型|固定收益|商業本票|本票|存款|貨幣市場|"
                   r"國債|政府債|抵押貸款債|擔保證券|可轉換|交換公司債")
EQUITY = re.compile(r"股權|普通股|特別股|股份(?!有限)|出資額|增資|認股|新股|股票")
LEASE = re.compile(r"使用權|租賃|承租|出租|租約|租金")
REALTY = re.compile(r"土地|廠房|不動產|房地|建物|大樓|樓層|地上權|停車位|房屋|辦公室")
BUILD = re.compile(r"新建工程|營造|建築|裝修|大樓|住宅|主體工程|土木|結構工程|委建|統包|整修|修繕|翻修|改建|增建")
INVEST = re.compile(r"投資案|參與.{0,12}投資|入股")
EQUIP = re.compile(r"設備|機台|機器|系統|器材|材料|光纜|伺服器|網路|儀器|模組|元件|零件|通信|電信|軟體|硬體|擴充|"
                   r"建設案|採購案|機電|廠務|無塵室|DSLAM|晶圓|原料|電力|電纜|變壓器")


def rule_subtype(p: dict, d: dict) -> tuple[str, bool]:
    if p.get("subtype") in ("資金貸與", "背書保證"):
        return p["subtype"], False
    if p["role"] in ("borrower", "guaranteed"):
        return ("資金貸與" if p["role"] == "borrower" else "背書保證"), False
    subj_core = re.sub(r"^.{0,60}?代.{0,60}?公告", "", d["subject"])     # drop "代子公司××公告": the actor's name is no evidence
    txt = f'{subj_core} {p.get("target", "")}'
    # keyword tests for equipment must not fire on words inside the counterparty's own name
    # ("陝西天宏硅材料有限責任公司" is not a materials purchase), so test a copy with the name removed.
    txt_ne = txt.replace(str(p.get("name", "")), " ") if p.get("name") else txt
    if p["role"] == "partner":
        return ("合資" if re.search(r"合資|共同投資|共同出資", txt) else
                "技術授權" if re.search(r"授權|技術移轉", txt) else "策略聯盟"), False
    if SECUR.search(txt):
        return "有價證券", False
    if LEASE.search(txt):
        return "租賃", False
    tgt = p.get("target", "").strip()
    if (EQUITY.search(tgt) or INVEST.search(txt_ne) or (EQUITY.search(subj_core) and not EQUIP.search(txt_ne))
            or (re.search(r"(公司|Co\.,?\s*Ltd\.?|Inc\.?|Limited|LIMITED|Corp\.?|L\.?P\.?)$", tgt)
                and not EQUIP.search(tgt))):
        return "股權交易", False
    if BUILD.search(txt_ne) or re.search(r"營造|建設|營建|建築", p["name"]):
        return "工程承攬", False
    if REALTY.search(txt_ne) and not EQUIP.search(txt_ne):
        return "不動產買賣", False
    if p["role"] == "seller":
        if p.get("from_subject") and not EQUIP.search(txt_ne):
            return "其他", False          # subject names a party but never says what was bought: no supply claim
        return "設備採購", True
    return "設備出售", False


LOW_SUBTYPES = {"不動產買賣", "租賃", "有價證券"}
BANK = re.compile(r"銀行|Bank|BANK|信用合作社|票券金融|保險|人壽|產險")


FIN_ACTOR = re.compile(r"人壽|保險|產險|證券|銀行|投信|投顧|創投|創業投資|期貨|金控|Global|投資")


def low_relevance(p: dict) -> bool:
    st = p["subtype"]
    if st in LOW_SUBTYPES:
        return True
    if st == "股權交易" and (p.get("fin_filer") or FIN_ACTOR.search(str(p.get("actor", "")))):
        return True                    # portfolio investment by a financial firm / investment arm
    if st == "工程承攬" and (BUILD.search(p.get("target", "") + p["name"] + str(p.get("subject_text", "")))
                         or re.search(r"營造|建設|營建|建築|室內裝修", p["name"])):
        return True
    if p["role"] == "lender" and BANK.search(p["name"]):
        return True                                                  # borrowing from a bank
    if re.search(r"營造|建築師|景觀|室內裝修|財團法人|基金會|政府|市政|公所|學校|大學|醫院|管理中心|委員會|管理局|"
                 r"國有財產|國稅|財政部|經濟部|交通部|國防部|科學園區|土地儲備|國土資源|土地發展", p["name"]):
        return True                    # building contractors / architects / public bodies: not a listed-firm link
    if st == "其他" and BUILD.search(str(p.get("target", "")) + str(p.get("subject_text", ""))):
        return True
    return False


GENERIC_HEAD = {"台灣", "中華", "中國", "國際", "大中", "新光", "台北", "台中", "高雄", "亞洲", "美商", "日商"}


def same_brand(cp: str, company_short: str, actor: str) -> bool:
    """Counterparty starts with the filer's (or acting subsidiary's) 2-char brand, e.g. 富邦金 / 富邦產物保險."""
    c = norm(cp)
    for ref in (company_short, actor):
        h = norm(ref)[:2]
        if len(h) == 2 and h not in GENERIC_HEAD and c.startswith(h):
            return True
    return False


# ---------------------------------------------------------------- build
DIRECTED = {"seller": ("cp", "co"), "buyer": ("co", "cp"), "borrower": ("co", "cp"), "lender": ("cp", "co"),
            "guaranteed": ("co", "cp"), "guarantor": ("cp", "co"), "licensor": ("cp", "co"),
            "licensee": ("co", "cp"), "investee": ("co", "cp")}
ROLE_ZH = {"seller": "相對人為賣方", "buyer": "相對人為買方", "borrower": "貸與對象", "lender": "相對人為貸方",
           "guaranteed": "背書對象", "guarantor": "相對人為保證人", "licensor": "相對人為授權方",
           "licensee": "相對人為被授權方", "investee": "股權標的", "partner": "合作夥伴", "other": "其他"}


def subject_only(details: dict[str, dict], covered: set[str]) -> list[dict]:
    """Announcements with no rule/LLM extraction (detail not fetched, or fetched but not sent to the LLM):
    take the counterparty from the subject if it names one."""
    out = []
    for i, d in list(details.items()):
        if i not in covered:
            for p in subject_party(d):
                p["id"] = i
                out.append(p)
    cand = pd.read_csv(RAW / "candidates.csv", dtype=str, keep_default_na=False)
    for r in cand.itertuples():
        i = f"{r.company_id}_{r.enter_date}_{r.serial}"
        if i in details or r.tier != "T0":
            continue
        d = dict(id=i, company_id=r.company_id, node_id=r.node_id, tier=r.tier, company_name=r.company_name,
                 market_kind=r.market_kind, enter_date=r.enter_date, serial=r.serial, date=r.date, time=r.time,
                 subject=r.subject, clause="（未取內文）", text="", from_subject=True)
        for p in subject_party(d):
            details[i] = d
            p["id"] = i
            out.append(p)
    return out


def actor_of(subject: str) -> str:
    """'代子公司日月光半導體製造(股)公司公告…' -> 日月光半導體製造(股)公司 ; otherwise 本公司."""
    m = re.search(r"代(?:重要)?子公司[\s（(]*(.{2,40}?(?:\(股\)公司|（股）公司|股份有限公司|有限公司|公司|Ltd\.?|Limited|Inc\.?)?)"
                  r"[\s)）]*公告", subject)
    return m.group(1).strip() if m else "本公司"


def load_parties(details: dict[str, dict]) -> list[dict]:
    """LLM output wins over rule output for the same announcement (the LLM read the whole notice)."""
    parties, llm_ids = [], set()
    for f in sorted((RAW / "llm" / "out").glob("batch_*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("id") not in details:
                continue
            llm_ids.add(rec["id"])
            for k, p in enumerate(rec.get("parties") or []):
                if not isinstance(p, dict) or not str(p.get("name", "")).strip():
                    continue
                p["id"], p["k"], p["extracted_by"] = rec["id"], k, EXTRACTOR_LLM
                parties.append(p)
    rule_ids = set()
    for line in (RAW / "extract_rule.jsonl").read_text(encoding="utf-8").splitlines():
        p = json.loads(line)
        d = details.get(p["id"])
        rule_ids.add(p["id"])
        if not d or p["id"] in llm_ids:
            continue
        p["subtype"], p["supply"] = rule_subtype(p, d)
        p["actor"], p["extracted_by"], p["k"] = actor_of(d["subject"]), "rule", 0
        parties.append(p)
    for p in subject_only(details, llm_ids | rule_ids):
        d = details[p["id"]]
        p["subtype"], p["supply"] = rule_subtype(p, d)
        if p["subtype"] in ("有價證券", "股權交易") and p["role"] == "seller":
            p["role"] = "investee"
        p["actor"], p["extracted_by"], p["k"] = actor_of(d["subject"]), "rule", 0
        parties.append(p)
    return parties


def fmt_amount(v) -> str:
    try:
        return f"{float(v):.0f}"
    except (TypeError, ValueError):
        return ""


def main() -> None:
    details = {}
    with open(RAW / "details.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d.get("tier") == "T0":                  # scope: the 150 competition stocks; T1 filers are deferred
                details[d["id"]] = d
    res = Resolver()
    parties = load_parties(details)
    reg_path = RAW / "rel_id_registry.csv"
    reg = (pd.read_csv(reg_path, dtype=str, keep_default_na=False) if reg_path.exists()
           else pd.DataFrame(columns=["key", "rel_id"]))
    registry = dict(zip(reg.key, reg.rel_id))
    next_no = max([int(r[3:]) for r in registry.values()] or [0]) + 1

    rows, terms, dropped_self = [], [], 0
    for p in parties:
        d = details[p["id"]]
        name = str(p["name"]).strip()
        if re.fullmatch(r"(母子|子|孫|母|本|關係|兄弟|聯屬|關聯|其|該)?(公司|企業)|.{0,1}", name):
            continue                                   # generic words, not a name
        cp_id, how = res.resolve(name)
        co_id = d["node_id"]
        if cp_id and cp_id == co_id:
            dropped_self += 1
            continue
        role = p.get("role") or "other"
        if p.get("subtype") in (None, ""):
            p["subtype"] = "其他"
        p.setdefault("subject_text", d["subject"])
        p["fin_filer"] = bool(re.match(r"28\d\d$|5880$|5876$|6023$", co_id))
        low = low_relevance(p)
        intra = str(p.get("intra_group", "?"))
        brand = same_brand(name, d["company_name"], str(p.get("actor") or ""))
        actor = str(p.get("actor") or "本公司")
        if actor.startswith("本公司"):                  # "本公司之分公司", "本公司及子公司X": still the filer itself
            actor = "本公司"
        co_raw = d["company_name"] if actor in ("本公司", "", d["company_name"]) else actor
        amount = p.get("amount")
        cur = (p.get("currency") or "").upper()
        has_amt = fmt_amount(amount) != ""
        notes = [f"細類={p['subtype']}", f"role={role}", f"相對人角色={ROLE_ZH.get(role, role)}",
                 f"intra_group={intra}", f"related_party={p.get('related_party', '?')}",
                 f"相對人關係={str(p.get('relation_to_company', '')).strip()[:60] or '未載明'}",
                 f"條款={d['clause']}", f"主旨={d['subject'][:60]}"]
        if p.get("target"):
            notes.append(f"標的={str(p['target'])[:50]}")
        if has_amt:
            notes.append(f"金額={fmt_amount(amount)} {cur}".strip())
        if actor not in ("本公司", "", d["company_name"]):
            notes.append(f"actor=子公司:{actor}")
        if d["company_id"] != co_id:
            notes.append(f"src_filer={d['company_id']}（前身代號）")
        if how:
            notes.append(f"resolved_via={how}")
        if re.search(r"補充|更正", d["subject"]):
            notes.append("補充或更正公告")
        if p.get("from_subject"):
            notes.append("from_subject_only")
        if p.get("terminated"):
            notes.append("terminated")
        if low:
            notes.append("low_relevance")
        if intra == "Y":
            notes.append("集團內")
        elif brand and intra != "N":
            notes.append("brand_match（名稱同集團字頭，疑似集團內）")
        weight = fmt_amount(amount) if has_amt and cur in ("TWD", "") else ""
        base = dict(weight=weight, weight_type="amount_twd" if weight else "",
                    confidence="A" if has_amt else "B", period=d["date"][:7], valid_from=d["date"], valid_to="",
                    source_type="mops_material",
                    source_ref=(f"https://mops.twse.com.tw/mops/api/t05st01_detail?companyId={d['company_id']}"
                                f"&marketKind={d['market_kind']}&enterDate={d['enter_date']}&serialNumber={d['serial']}"),
                    source_page=f"{d['company_id']} {d['date']} {d['time']} 序號{d['serial']} {d['clause']}",
                    snippet=re.sub(r"\s+", " ", str(p.get("snippet", "")))[:200], extracted_by=p["extracted_by"],
                    verified="none")

        def ends(direction: tuple[str, str] | None) -> tuple[str, str, str, str, str]:
            co, cp = (co_id, co_raw), (cp_id, name)
            if direction is None:                                    # undirected: src < dst by id or raw
                a, b = sorted([co, cp], key=lambda x: x[0] or x[1])
                return a[0], b[0], a[1], b[1], "N"
            s, t = (co, cp) if direction == ("co", "cp") else (cp, co)
            return s[0], t[0], s[1], t[1], "Y"

        rels = [("contract", DIRECTED.get(role))]
        if p.get("supply") and role in ("seller", "buyer") and not low:
            rels.append(("supplier_of", DIRECTED[role]))
        for relation, direction in rels:
            src, dst, src_raw, dst_raw, directed = ends(direction)
            key = f"{p['id']}|{p['k']}|{norm(name)}|{relation}"
            if key not in registry:
                registry[key] = f"MM_{next_no:06d}"
                next_no += 1
            rows.append(dict(rel_id=registry[key], src=src, dst=dst, src_raw=src_raw, dst_raw=dst_raw,
                             relation=relation, directed=directed, notes=";".join(notes), **base))
        if p.get("terminated"):
            terms.append(dict(company=co_id, company_raw=co_raw, counterparty=cp_id, counterparty_raw=name,
                              date=d["date"], subtype=p["subtype"], subject=d["subject"],
                              snippet=base["snippet"], source_ref=base["source_ref"]))

    OUT.mkdir(parents=True, exist_ok=True)
    edges = pd.DataFrame(rows, columns=COLUMNS).sort_values(["valid_from", "rel_id"])
    edges = edges.drop_duplicates("rel_id")
    ids = {json.loads(x)["rel_id"] for f in (RAW / "precision").glob("judged_*.jsonl")      # keep spot-check marks
           for x in f.read_text(encoding="utf-8").splitlines() if x.strip()}                 # across rebuilds
    edges.loc[edges.rel_id.isin(ids), "verified"] = "spot"
    edges.to_csv(OUT / "edges.csv", index=False, encoding="utf-8")
    pd.DataFrame(sorted(registry.items()), columns=["key", "rel_id"]).to_csv(reg_path, index=False, encoding="utf-8")
    pd.DataFrame(terms).to_csv(OUT / "terminations.csv", index=False, encoding="utf-8")
    # Unresolved counterparties ranked by how many distinct T0/T1 filers name them: candidates for new nodes.
    c = edges[(edges.relation == "contract") & ~edges.notes.str.contains("low_relevance")]
    un = pd.concat([c.loc[c.src == "", ["src_raw", "dst"]].rename(columns={"src_raw": "raw", "dst": "filer"}),
                    c.loc[c.dst == "", ["dst_raw", "src"]].rename(columns={"dst_raw": "raw", "src": "filer"})])
    un = (un.groupby("raw").agg(rows=("filer", "size"), filers=("filer", lambda x: ";".join(sorted(set(x)))))
          .sort_values("rows", ascending=False).reset_index())
    un["suggested_listed_parent"] = [next((t for rx, t in SUGGEST if re.search(rx, r, re.I)), "") for r in un.raw]
    un.to_csv(OUT / "unresolved_counterparties.csv", index=False, encoding="utf-8")
    print(f"parties={len(parties)} edges={len(edges)} (contract={sum(edges.relation == 'contract')}, "
          f"supplier_of={sum(edges.relation == 'supplier_of')}) self_loops_dropped={dropped_self} "
          f"terminations={len(terms)}")
    coverage(edges, res)


def coverage(edges: pd.DataFrame, res: Resolver) -> None:
    nodes = load_nodes()
    t0 = set(nodes.loc[nodes.graph_tier == "T0", "node_id"])
    base_edges = pd.read_csv(ROOT / "edges.csv", dtype=str, keep_default_na=False)
    zero = t0 - set(base_edges.src) - set(base_edges.dst)
    e = edges[edges.relation == "contract"].copy()
    e["year"] = e.valid_from.str[:4].astype(int)
    e["low"] = e.notes.str.contains("low_relevance")
    # conservative "group-internal": stated intra-group, a stated related party, or a shared brand prefix
    e["intra"] = e.notes.str.contains("intra_group=Y|related_party=Y|brand_match", regex=True)
    pairs = []
    for r in e.itertuples():
        for a, b in ((r.src, r.dst), (r.dst, r.src)):
            if a in t0 and b:
                pairs.append((a, b, r.year, r.low, r.intra, b in res.priced))
    pr = pd.DataFrame(pairs, columns=["node", "nbr", "year", "low", "intra", "priced"])
    variants = {"all": pr, "excl_low": pr[~pr.low], "excl_low_intra": pr[~pr.low & ~pr.intra]}
    out = []
    for y in YEARS:
        row = {"year": y}
        for name, v in variants.items():
            vy = v[v.year == y]
            vc = v[v.year <= y]
            row[f"{name}_nodes"] = vy.node.nunique()
            row[f"{name}_nodes_priced_nbr"] = vy[vy.priced].node.nunique()
            row[f"{name}_cum_nodes"] = vc.node.nunique()
            row[f"{name}_cum_priced"] = vc[vc.priced].node.nunique()
        out.append(row)
    cov = pd.DataFrame(out)
    tot = {"year": "2013-2024"}
    for name, v in variants.items():
        tot[f"{name}_nodes"] = v.node.nunique()
        tot[f"{name}_nodes_priced_nbr"] = v[v.priced].node.nunique()
        tot[f"{name}_cum_nodes"] = v.node.nunique()
        tot[f"{name}_cum_priced"] = v[v.priced].node.nunique()
    cov = pd.concat([cov, pd.DataFrame([tot])], ignore_index=True)
    cov.to_csv(OUT / "coverage.csv", index=False, encoding="utf-8")
    # Every zero-edge T0 node (absent from the base edges.csv) with what this source gave it, per variant.
    names = dict(zip(nodes.node_id, nodes.name))
    rows = []
    for n in sorted(zero):
        ext, lowi = variants["excl_low_intra"], variants["all"]
        e_nb = sorted(set(ext.loc[ext.node == n, "nbr"]))
        a_nb = sorted(set(lowi.loc[lowi.node == n, "nbr"]))
        e_priced = [b for b in e_nb if b in res.priced]
        yrs = sorted(set(ext.loc[ext.node == n, "year"]))
        status = ("external" if e_nb else "group_or_low_only" if a_nb else "none")
        rows.append(dict(node_id=n, name=names.get(n, ""), status=status,
                         external_priced_nbr="Y" if e_priced else "N", n_external_nbr=len(e_nb),
                         external_years=f"{yrs[0]}-{yrs[-1]}" if yrs else "",
                         external_neighbors=";".join(e_nb), group_or_low_neighbors=";".join(sorted(set(a_nb) - set(e_nb)))))
    zdf = pd.DataFrame(rows)
    zdf.to_csv(OUT / "zero_edge_status.csv", index=False, encoding="utf-8")
    z, zp = zdf[zdf.status == "external"], zdf[zdf.external_priced_nbr == "Y"]
    zany = zdf[zdf.status != "none"]
    print(cov.to_string(index=False))
    print(f"zero-edge nodes: {len(zero)}; external neighbor (excl low & intra): {len(z)}; with priced external "
          f"neighbor: {len(zp)}; any neighbor incl. low/group: {len(zany)}")


if __name__ == "__main__":
    main()
