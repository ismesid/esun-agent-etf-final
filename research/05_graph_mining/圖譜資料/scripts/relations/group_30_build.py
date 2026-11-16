"""Build relations/group/ from the parsed MOPS insider tables (run group_20_parse.py first).

Outputs
  relations/group/edges.csv   owns (holder -> company, weight = ownership_pct) and same_group (undirected)
  relations/group/groups.csv  period, node_id, group_id, group_name, 依據, valid_from, valid_to
  raw/group/holders_resolved.csv, raw/group/components.csv   intermediate tables for checking

Group rule (per snapshot month, explicit thresholds; README §歸併規則):
  a link holder H -> company Y counts when H is not a government / state-owned / fund / trust holder and
    (a) H holds >= 20% of Y's issued shares (IFRS presumption of significant influence), or
    (b) H controls Y's board: H holds the chair (董事長本人 is H) or at least half of the non-independent
        director seats, or
    (c) Y is listed as H's subsidiary in H's own MOPS filing (金控子公司 section), or
    (d) H is itself a Taiwan-listed company holding a non-independent board or supervisor seat in Y
        and >= 1% of Y's shares;
  and between two listed companies
    (e) the same natural person is chairman of both (董事長本人 or 董事長之法人代表人);
  plus, when relations/annual_report/affiliates.csv exists,
    (f) the reporter and a member of its annual-report 關係企業 chart, or a 綜合持股 / top-10 holding >= 20%.
  A 10%+ holder without board control is NOT a link (e.g. 華碩 13% of 研華 with no seat).
  Groups are the connected components of these links (so chains through unlisted holding companies count
  as indirect control), keeping components with >= 2 Taiwan-listed members.
"""
from __future__ import annotations

import re
import unicodedata
from itertools import combinations

import pandas as pd

from group_10_fetch import SNAPSHOTS
from group_common import OUT, RAW, ROOT, read_csv

DIRECTOR_SEATS = {"董事長本人", "副董事長本人", "常務董事本人", "董事本人"}   # non-independent directors
SEATS = DIRECTOR_SEATS | {"監察人本人", "常駐監察人本人"}
HOLDER_TITLES = SEATS | {"大股東本人"}
ENTITY_KW = ("公司", "股份", "有限", "財團法人", "社團法人", "基金", "委員會", "協會", "學校", "大學", "醫院",
             "政府", "銀行", "合作社", "信託", "專戶", "企業", "實業", "投資", "工業", "交通部", "財政部",
             "經濟部", "國防部", "內政部", "勞動部", "行政院", "國庫", "管理會", "事業處", "工會", "郵政",
             "INC", "LTD", "LIMITED", "CORP", "CO.", "LLC", "L.P.", "HOLDING", "BANK", "FUND", "TRUST",
             "S.A.", "GMBH", "B.V.", "N.V.", "PTE", "INVESTMENT", "CAPITAL", "GROUP", "COMPANY", "PLC",
             "ENTERPRISE", "INDUSTR", "INTERNATIONAL", "TECHNOLOG", "VENTURE", "PARTNERS")
GOV_KW = ("交通部", "財政部", "經濟部", "國防部", "內政部", "行政院", "國庫", "政府", "國家發展基金",
          "國軍", "退除役官兵", "中央銀行", "臺灣銀行", "台灣銀行", "土地銀行", "中華郵政", "臺灣菸酒",
          "台灣菸酒", "台灣電力", "臺灣電力", "台灣中油", "臺灣中油", "國營", "公營",
          "中華航空事業發展基金會", "工業技術研究院", "資訊工業策進會")   # government-endowed foundations
FUND_KW = ("勞動部", "勞工保險", "勞工退休", "勞退", "退休基金", "退撫", "撫卹", "專戶", "受託", "託管",
           "保管", "信託財產", "證券投資信託基金", "ETF", "存託")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s)).upper()
    s = re.sub(r"\s+", "", s).replace("臺", "台").replace("(股)公司", "股份有限公司")
    return s.strip(".,")


FOREIGN_PREFIX = re.compile(r"^(英屬維京群島|英屬蓋曼群島|英屬開曼群島|開曼群島|維京群島|百慕達|薩摩亞|賴比瑞亞|模里西斯|"
                            r"馬來西亞|新加坡|盧森堡|香港|荷蘭|瑞士|日|美|韓|德|英|法|澳)商")


def short(s: str) -> str:
    s = FOREIGN_PREFIX.sub("", norm(s))
    for suf in ("股份有限公司", "有限公司", "株式會社", "公司", "CO.,LTD", "CO.LTD", "COMPANY,LIMITED",
                "CORPORATION", "CORP", "INC", "LIMITED", "LTD", "CO"):
        if s.endswith(suf):
            s = s[: -len(suf)].strip(".,")
    return s


def hkey(name: str) -> str:
    """Graph key of an unlisted entity: its name without the legal-form suffix (公司法 §18 forbids two
    companies with the same name, and Foxconn (Far East) Ltd / Limited are the same holder)."""
    k = short(name)
    return "H:" + (k if len(k) >= 2 else norm(name))


def is_entity(name: str) -> bool:
    n = norm(name)
    return any(k in n for k in map(norm, ENTITY_KW))


def holder_type(name: str) -> str:
    n = norm(name)
    if any(norm(k) in n for k in FUND_KW) or (("基金" in n) and ("基金會" not in n)):
        return "fund"
    if any(norm(k) in n for k in GOV_KW) or re.search(r"(縣|市)政府|[^會]部$", n):
        return "gov"
    if any(k in n for k in ("人壽", "保險", "證券投資信託", "投信", "銀行", "證券")):
        return "fin"
    if "財團法人" in n or "基金會" in n or "委員會" in n:
        return "foundation"
    return "corp"


def valid_from_of(ym: str, tdays: pd.DatetimeIndex) -> pd.Timestamp:
    """Insider holdings of month M must be filed by the 15th of M+1 (證券交易法 §25 II); use the first
    trading day on or after that 15th (bday roll after the node-data calendar ends)."""
    d = (pd.Period(ym) + 1).start_time + pd.Timedelta(days=14)
    later = tdays[tdays >= d]
    if len(later) and d <= tdays[-1]:
        return later[0]
    return d + pd.offsets.BDay(0)


class Resolver:
    def __init__(self):
        nd = read_csv(ROOT / "ref" / "name_dict.csv")
        comp = read_csv(RAW / "companies.csv")
        nodes = read_csv(ROOT / "nodes.csv")
        self.full, self.short_ = {}, {}
        pairs = [(c, n) for c, n in zip(nd.code, nd.name_full)] + [(c, n) for c, n in zip(nd.code, nd.name_en_short)]
        pairs += [(c, n) for c, n in zip(comp.code, comp.name)] + [(c, n) for c, n in zip(comp.code, comp.old_name)]
        for nid, nm, al in zip(nodes.node_id, nodes.name, nodes.aliases):
            pairs += [(nid, nm)] + [(nid, a) for a in al.split(";")]
        amb = set()
        for code, name in pairs:
            if not name or len(norm(name)) < 3:
                continue
            for d, k in ((self.full, norm(name)), (self.short_, short(name))):
                if len(k) < 3:
                    continue
                if k in d and d[k] != code:
                    amb.add((id(d), k))
                d.setdefault(k, code)
        for dd, k in amb:
            (self.full if dd == id(self.full) else self.short_).pop(k, None)
        self.listed = set(nd.code) | set(comp.code)

    def __call__(self, name: str) -> tuple[str, str]:
        k = norm(name)
        if k in self.full:
            return self.full[k], "full"
        s = short(name)
        if len(s) >= 3 and s in self.short_:
            code = self.short_[s]
            # "日商全家便利商店" is FamilyMart Japan, not 5903: a foreign-registered holder never resolves to a
            # Taiwan stock code through the suffix-stripped form
            if FOREIGN_PREFIX.match(norm(name)) and re.fullmatch(r"\d{4}", code):
                return "", ""
            return code, "short"
        return "", ""


class UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


# ordered: the first code found among a group's listed members names the group
GROUP_NAMES = [("1301", "台塑集團"), ("1303", "台塑集團"), ("1326", "台塑集團"), ("6505", "台塑集團"),
               ("1216", "統一集團"), ("2603", "長榮集團"), ("2618", "長榮集團"), ("2881", "富邦集團"),
               ("1402", "遠東集團"), ("2317", "鴻海集團"), ("3231", "緯創集團"), ("5483", "中美晶集團"),
               ("2885", "元大集團"), ("2882", "國泰集團"), ("2303", "聯電集團"), ("2330", "台積電集團"),
               ("1101", "台泥集團"), ("2002", "中鋼集團"), ("2891", "中信金集團"), ("2888", "新光集團"),
               ("9945", "潤泰集團"), ("1605", "華新集團"), ("2201", "裕隆集團"), ("1907", "永豐餘集團"),
               ("2357", "華碩集團"), ("2353", "宏碁集團"), ("2324", "仁寶集團"), ("2382", "廣達集團"),
               ("2308", "台達電集團"), ("3711", "日月光投控集團"), ("2412", "中華電信集團"),
               ("2105", "正新集團"), ("1722", "台肥集團"), ("2883", "開發金(凱基)集團"), ("2890", "永豐金集團"),
               ("2887", "台新集團"), ("2884", "玉山金集團"), ("2892", "第一金集團"), ("2886", "兆豐金集團"),
               ("2880", "華南金集團"), ("5880", "合庫金集團"), ("2801", "彰銀集團"), ("2610", "華航集團"),
               ("2609", "陽明集團"), ("2615", "萬海集團"), ("1504", "東元集團"), ("2301", "光寶集團"),
               ("4938", "和碩集團"), ("2409", "友達集團"), ("2337", "旺宏集團"), ("2207", "和泰集團"),
               ("1102", "遠東集團"), ("2344", "華新集團"), ("2408", "台塑集團"), ("8046", "台塑集團")]


def lab(k: str, short_name: dict) -> str:
    return k[2:] if k.startswith("H:") else f"{k}{short_name.get(k, '')}"


def load_holders():
    """holdings.csv -> one row per (company, month, section, holder) with resolution and pct."""
    allrows = read_csv(RAW / "holdings.csv")
    sec = ["code", "ym", "section", "sub_code"]
    board_n = allrows[allrows.title.isin(DIRECTOR_SEATS)].groupby(sec).size().rename("board_n")
    h = allrows[allrows.title.isin(HOLDER_TITLES) & allrows.holder.map(is_entity)].copy()
    h["shares_now"] = pd.to_numeric(h.shares_now, errors="coerce").fillna(0)
    h["row"] = h.row.astype(int)
    h["dseat"] = h.title.isin(DIRECTOR_SEATS).astype(int)
    sh = pd.read_csv(RAW / "shares.csv", dtype={"code": str})
    shares = dict(zip(zip(sh.ym, sh.code), sh.shares))
    resolve = Resolver()
    # one holder = one normalised name: MOPS spells the same legal entity two ways in one table
    # (維達開發股份有限公司 / 維達開發（股）公司; 元大金融控股(股)公司 / 元大金融控股股份有限公司), and each spelling would
    # otherwise become its own owns edge and split the seat count
    h["hn"] = h.holder.map(norm)
    g = h.groupby(sec + ["company", "hn"], sort=True)
    hold = g.agg(holder=("holder", "first"), shares=("shares_now", "max"), row=("row", "min"),
                 file=("file", "first"), seats_n=("dseat", "sum"),
                 carried_from=("carried_from", "first"),
                 titles=("title", lambda s: "、".join(sorted(set(s))))).reset_index()
    hold = hold.merge(board_n.reset_index(), on=sec, how="left").fillna({"board_n": 0})
    hold["seat"] = hold.titles.map(lambda t: any(x in t.split("、") for x in SEATS))
    hold["chair"] = hold.titles.map(lambda t: "董事長本人" in t.split("、"))   # not 副董事長本人
    hold["htype"] = hold.holder.map(holder_type)
    res = hold.holder.map(resolve)
    hold["src_code"] = [r[0] for r in res]
    hold["src_how"] = [r[1] for r in res]
    dres = [(c, "queried") if s == "parent" else resolve(n) for c, s, n in zip(hold.code, hold.section, hold.company)]
    hold["dst_code"] = [r[0] for r in dres]
    data_ym = [cf or ym for cf, ym in zip(hold.carried_from, hold.ym)]   # share count of the data month
    hold["denom"] = [shares.get((dy, c)) if s == "parent" else float("nan")
                     for dy, c, s in zip(data_ym, hold.code, hold.section)]
    hold["pct"] = hold.shares / hold.denom.astype(float) * 100
    # a share count above the issued shares means the two counts are on different bases (split, par-value
    # change, stock dividend not yet in MI_QFIIS); such a pct is dropped, not capped
    hold["pct_invalid"] = hold.pct > 100
    hold.loc[hold.pct_invalid, "pct"] = float("nan")
    hold["ks"] = [c if c else hkey(n) for c, n in zip(hold.src_code, hold.holder)]
    hold["kd"] = [c if s == "parent" else (d if d else hkey(n))
                  for c, s, d, n in zip(hold.code, hold.section, hold.dst_code, hold.company)]
    # FHC subsidiary sections give short names (國壽); tie such a name to a holder's full name when exactly
    # one holder name has it as its suffix-stripped form
    full_by_short = {}
    for n in set(hold.holder):
        full_by_short.setdefault(short(n), set()).add(hkey(n))
    sub_map = {}
    for n in set(hold.loc[hold.section == "sub", "company"]):
        cand = full_by_short.get(short(n), set())
        if len(cand) == 1:
            sub_map[hkey(n)] = next(iter(cand))
    hold["kd"] = hold.kd.map(lambda k: sub_map.get(k, k))
    selfref = hold.ks == hold.kd   # a holder resolved to the company itself is a mis-resolution
    hold.loc[selfref, "src_code"] = ""
    hold.loc[selfref, "src_how"] = ""
    hold.loc[selfref, "ks"] = hold.loc[selfref, "holder"].map(hkey)
    return hold, shares


def control_links(hold: pd.DataFrame, chairs: pd.DataFrame, directors: pd.DataFrame, ym: str,
                  listed: set) -> pd.DataFrame:
    """Rows ks, kd, rule, pct, how for one snapshot (rules a-e in the module docstring)."""
    x = hold[(hold.ym == ym) & (hold.shares > 0) & ~hold.htype.isin(["gov", "fund"])]
    rule = pd.Series("", index=x.index)
    rule[x.pct >= 20] = "a"
    rule[(rule == "") & (x.chair | ((x.board_n > 0) & (x.seats_n * 2 >= x.board_n)))] = "b"
    rule[(rule == "") & (x.section == "sub")] = "c"
    # d: a listed holder with a seat and >= 1%, and >= 10%, or >= 2 seats, or Y also holds H (cross-holding);
    # a single seat on a small stake is a strategic investment (統一 8% of 葡萄王), not a group tie
    cand = (rule == "") & x.seat & x.src_code.isin(listed) & (x.section == "parent") & (x.pct >= 1)
    pairs = {(a, b) for a, b in zip(x.ks, x.kd)}
    recip = pd.Series([(kd, ks) in pairs for ks, kd in zip(x.ks, x.kd)], index=x.index)
    rule[cand & ((x.pct >= 10) | (x.seats_n >= 2) | recip)] = "d"
    x = x.assign(rule=rule, recip=recip)[rule != ""]

    def how(r):
        t = {"a": "a 持股", "b": "b 董事長席" if r.chair else f"b 董事席 {r.seats_n}/{r.board_n}",
             "c": "c 金控子公司",
             "d": "d 上市櫃互派董監" + ("（交叉持股）" if r.recip and r.pct < 10 and r.seats_n < 2 else "")}[r.rule]
        return t + ("" if pd.isna(r.pct) else f" {r.pct:.1f}%")

    out = x[["ks", "kd", "rule", "pct", "file"]].assign(how=[how(r) for r in x.itertuples()])
    c = chairs[(chairs.ym == ym) & chairs.code.isin(listed)]
    d = directors[(directors.ym == ym) & directors.code.isin(listed)]
    boards = d.groupby("code").person.agg(set).to_dict()
    ent = hold[(hold.ym == ym) & hold.seat & (hold.section == "parent")]
    for code, part in ent.groupby("code"):   # corporate directors count as shared board members too
        boards.setdefault(code, set()).update("H:" + part.ks)
    f = []
    for person, part in c.groupby("person"):
        files = dict(zip(part.code, part.file))
        codes = sorted(files)
        for a, b in combinations(codes, 2):
            # same name is not enough (two people can share a name): the boards must share another member
            if len(boards.get(a, set()) & boards.get(b, set())) >= 2:
                f.append(dict(ks=a, kd=b, rule="e", pct=float("nan"), file=f"{files[a]};{files[b]}",
                              how=f"e 董事長同為{person}"))
    # reciprocal chairman interlock: the chairman of A sits on B's board (non-independent) and vice versa
    seats_of = d.groupby("person").code.agg(set).to_dict()
    chair_of = c.groupby("code").person.agg(set).to_dict()
    fileof = dict(zip(c.code, c.file))
    done = set()
    for a, pa in chair_of.items():
        for p in pa:
            for b in seats_of.get(p, set()) - {a}:
                if frozenset((a, b)) in done or b not in chair_of:
                    continue
                pb = chair_of[b] & boards.get(a, set())
                if pb and not (pa & chair_of[b]):
                    done.add(frozenset((a, b)))
                    f.append(dict(ks=a, kd=b, rule="e", pct=float("nan"), file=f"{fileof[a]};{fileof[b]}",
                                  how=f"e 董事長互任董事（{p}、{sorted(pb)[0]}）"))
    return pd.concat([out, pd.DataFrame(f, columns=out.columns)], ignore_index=True)


DIRECTOR_PERSON_TITLES = {"董事長本人", "董事長之法人代表人", "副董事長本人", "副董事長之法人代表人", "常務董事本人",
                          "常務董事之法人代表人", "董事本人", "董事之法人代表人"}   # non-independent directors


def load_chairs() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Natural-person chairman (董事長本人 or 董事長之法人代表人) and non-independent director persons of each
    queried company-month."""
    h = read_csv(RAW / "holdings.csv")
    h = h[(h.section == "parent") & h.title.isin(DIRECTOR_PERSON_TITLES) & ~h.holder.map(is_entity)]
    h = h.assign(person=h.holder.map(norm))
    h = h[h.person.str.len() >= 2]
    chairs = h[h.title.str.startswith("董事長")][["code", "ym", "person", "file"]].drop_duplicates(["code", "ym", "person"])
    directors = h[["code", "ym", "person"]].drop_duplicates()
    return chairs, directors


AFFILIATES = ROOT / "relations" / "annual_report" / "affiliates.csv"
GENERIC = {"PRIVATE", "LIMITED", "LTD", "PTE", "SDN", "BHD", "INC", "CO", "CORP", "CORPORATION", "COMPANY",
           "INVESTMENT", "INVESTMENTS", "HOLDING", "HOLDINGS", "INTERNATIONAL", "TECHNOLOGY", "TECHNOLOGIES",
           "GROUP", "TRADING", "INDUSTRIAL", "INDUSTRIES", "ELECTRONICS", "ENTERPRISE", "ENTERPRISES", "GLOBAL",
           "ASIA", "PACIFIC", "EUROPE", "AMERICA", "USA", "US", "JAPAN", "KOREA", "CHINA", "HK", "HONG", "KONG",
           "SINGAPORE", "MALAYSIA", "THAILAND", "VIETNAM", "INDIA", "INDONESIA", "PHILIPPINES", "MEXICO",
           "GERMANY", "NETHERLANDS", "UK", "B.V", "N.V", "GMBH", "S.A", "LLC", "L.P", "LP", "PLC", "AG", "THE", "OF",
           "MANUFACTURING", "DEVELOPMENT", "SERVICE", "SERVICES", "SOLUTIONS", "SYSTEMS", "MATERIALS", "PRODUCTS",
           "ENERGY", "MANAGEMENT", "ENGINEERING", "SALES", "MARKETING", "LOGISTICS", "CHEMICAL", "PRECISION"}


def complete_name(name: str) -> bool:
    """A registered-looking name: after dropping parenthesised places and legal suffixes, at least 3 CJK
    characters, or at least one non-generic English word of >= 3 letters."""
    s = re.sub(r"\([^)]*\)", " ", unicodedata.normalize("NFKC", str(name)).upper())
    cjk = re.findall(r"[一-鿿]", short(s))
    if len(cjk) >= 3:
        return True
    words = [w.strip(".") for w in re.split(r"[^A-Z0-9.&]+", s) if w.strip(".")]
    return any(len(w) >= 3 and w not in GENERIC for w in words)


def load_affiliates(vf: dict) -> pd.DataFrame:
    """Rule f links from the annual-report agent's affiliates.csv (if it exists), used conservatively because
    that file is rule/LLM-extracted and unverified:
      - 綜合持股 (reporter holds, combined direct + indirect) >= 20%: a directed control link; the top-10
        shareholder section is not used (it mixes in preferred-share tables, e.g. 中壽 "20%" of 台泥's preferred
        shares, and any > 10% holder of a listed company is already in the MOPS insider table);
      - 關係企業 chart: only (i) two listed companies that list each other (report years within 1), or
        (ii) an unlisted name that is also a corporate insider in the MOPS tables; direction is not stated.
    A report announced on day d is attached to the first snapshot whose valid_from is after d (no look-ahead)."""
    cols = ["ym", "ks", "kd", "rule", "pct", "file", "how"]
    if not AFFILIATES.exists():
        return pd.DataFrame(columns=cols)
    a = read_csv(AFFILIATES)
    # names already in the MOPS insider tables; matched exactly or by the suffix-stripped form (Foxconn (Far East)
    # Limited / Ltd), and then keyed exactly like the insider-table node so chains connect
    holders = set(read_csv(RAW / "holdings.csv").holder)
    known = {hkey(h) for h in holders}

    def known_key(name: str) -> str | None:
        k = hkey(name)
        return k if k in known else None

    aff_listed = a[(a.section == "affiliates") & a.affiliate_id.str.fullmatch(r"\d{4}")]
    listed_pairs = {(r, x, int(y)) for r, x, y in zip(aff_listed.reporter, aff_listed.affiliate_id, aff_listed.report_year)}
    order = sorted(vf)
    rows = []
    for r in a.itertuples():
        ym = next((m for m in order if str(vf[m]) > r.valid_from), None)
        if ym is None or not r.valid_from:
            continue
        listed_id = re.fullmatch(r"\d{4}", r.affiliate_id or "")
        if not listed_id and (holder_type(r.affiliate_raw) in ("gov", "fund")
                              or (known_key(r.affiliate_raw) is None and not complete_name(r.affiliate_raw))):
            continue   # name fragments ("PRIVATE LIMITED", "(深圳)有限公司") would bridge unrelated groups
        other = r.affiliate_id if listed_id else hkey(r.affiliate_raw)
        pct = pd.to_numeric(pd.Series([r.綜合持股比例 or r.持股比例]), errors="coerce").iloc[0]
        if r.section == "affiliates":
            y = int(r.report_year)
            if listed_id and any((r.affiliate_id, r.reporter, y + d) in listed_pairs for d in (-1, 0, 1)):
                ks, kd, how = r.reporter, other, "f 年報關係企業（雙方互列）"
            elif not listed_id and known_key(r.affiliate_raw):
                ks, kd, how = r.reporter, other, "f 年報關係企業（且為 MOPS 法人內部人）"
            else:
                continue
        elif r.section == "crossholding" and pct >= 20:
            ks, kd, how = r.reporter, other, f"f 年報綜合持股 {pct:.1f}%"
        else:
            continue
        rows.append(dict(ym=ym, ks=ks, kd=kd, rule="f", pct=pct, how=how,
                         file=f"relations/annual_report/affiliates.csv FY{r.report_year} p{r.page}"))
    return pd.DataFrame(rows, columns=cols).drop_duplicates(["ym", "ks", "kd", "how"])


def link_priority(rule: str, how: str, pct: float) -> tuple:
    p = 0.0 if pd.isna(pct) else float(pct)
    if rule in ("a", "f"):
        return (5, p)
    if rule == "b":
        return (4 if "董事長席" in how else 3, p)
    return {"c": (2, p), "d": (1, p)}.get(rule, (0, p))


def use_links(x: pd.DataFrame) -> pd.Series:
    """Which links join groups. All do, except at a shared investee: when listed companies that are not
    linked to each other each have a control link (a/b/c/d/f) into the same company, only the holders on the
    side of the strongest link (link_priority) join, so a JV goes to its larger parent and co-owners are not
    merged (中華東南亞控股: 中華電 51%, 台達電 44%; 台灣高鐵: seats held by 中鋼、台泥、遠東新…)."""
    used = pd.Series(True, index=x.index)
    pairs = {frozenset((a, b)) for a, b in zip(x.ks, x.kd)}
    ctrl = x[~x.ks.str.startswith("H:") & (x.rule != "e") & ~x.how.str.startswith("f 年報關係企業")]
    for kd, part in ctrl.groupby("kd"):
        holders = sorted(set(part.ks))
        if len(holders) < 2:
            continue
        # cluster the listed holders by direct links among themselves (台塑、南亞、台化 all hold 台塑化 and hold
        # each other: one cluster). Several clusters = co-owners from different groups (台灣高鐵, JVs):
        # only the cluster holding the strongest link joins
        uf = UF()
        for a, b in combinations(holders, 2):
            uf.find(a), uf.find(b)
            if frozenset((a, b)) in pairs:
                uf.union(a, b)
        if len({uf.find(h) for h in holders}) < 2:
            continue
        best = max(part.index, key=lambda i: link_priority(part.at[i, "rule"], part.at[i, "how"], part.at[i, "pct"]))
        keep = uf.find(part.at[best, "ks"])
        used[part.index[[uf.find(h) != keep for h in part.ks]]] = False
    return used


def main():
    tdays = pd.DatetimeIndex(pd.read_csv(ROOT / "raw" / "nodedata" / "market" / "trading_days.csv",
                                         parse_dates=["date"]).date)
    order = sorted(SNAPSHOTS)
    vf = {ym: valid_from_of(ym, tdays).date() for ym in order}
    vt = {ym: (vf[order[i + 1]] if i + 1 < len(order) else "") for i, ym in enumerate(order)}
    aff = load_affiliates(vf)
    print(f"annual-report affiliate links: {len(aff)}" + ("" if AFFILIATES.exists() else " (affiliates.csv not found)"))
    src = read_csv(ROOT / "ref" / "node_sources.csv")
    code2node = {}
    for nid, cat, ps, rid in zip(src.node_id, src.category, src.price_symbol, src.revenue_id):
        if cat in ("tw_public", "tw_emerging"):
            for c in (ps, rid):
                if c.isdigit():
                    code2node[c] = nid
    names = read_csv(ROOT / "ref" / "name_dict.csv")
    short_name = dict(zip(names.code, names.name_short))
    comp_names = read_csv(RAW / "companies.csv")
    for c, a in zip(comp_names.code, comp_names.abbr):
        short_name.setdefault(c, a.strip())
    hold, shares = load_holders()
    hold.to_csv(RAW / "holders_resolved.csv", index=False, encoding="utf-8")
    chairs, directors = load_chairs()

    # ---- groups per snapshot
    comp_rows, group_rows, sg_rows, link_rows = [], [], [], []
    prev = {}
    for ym in order:
        listed = {c for (y, c) in shares if y == ym and len(c) == 4}
        x = control_links(hold, chairs, directors, ym, listed)
        fx = aff[aff.ym == ym].drop(columns="ym")
        if len(fx):
            x = pd.concat([x, fx], ignore_index=True)
        x = x.reset_index(drop=True)
        x["used"] = use_links(x)
        link_rows.append(x.assign(period=ym))
        x = x[x.used]
        uf = UF()
        direct = set()
        for ks, kd, r in zip(x.ks, x.kd, x.rule):
            uf.union(ks, kd)
            if r in ("a", "b", "c", "f"):  # direct control / stated affiliation -> confidence B; else C
                direct.add(frozenset((ks, kd)))
        comps = {}
        for k in list(uf.p):
            comps.setdefault(uf.find(k), set()).add(k)
        new_prev = {}
        for members in sorted(comps.values(), key=lambda s: sorted(s)):
            lm = sorted(m for m in members if m in listed)
            if len(lm) < 2:
                continue
            outdeg = {m: int(((x.ks == m) & x.kd.isin(members)).sum()) for m in lm}
            # id: a known group's key company if present; else the id of the previous snapshot's group with the
            # largest overlap (if still free); else the member controlling most other members
            named = next((c for c, _ in GROUP_NAMES if c in lm), None)
            overlap = sorted(((len(prev[g] & set(lm)), g) for g in prev if prev[g] & set(lm)), reverse=True)
            anchor = named or sorted(lm, key=lambda m: (-outdeg[m], m))[0]
            if named:
                gid = f"grp_{named}"
            else:
                gid = next((g for _, g in overlap if g not in new_prev and g[4:] in lm), f"grp_{anchor}")
            if gid in new_prev:
                gid = f"grp_{anchor}_{len(new_prev)}"
            new_prev[gid] = set(lm)
            gname = next((n for c, n in GROUP_NAMES if c in lm), f"{short_name.get(anchor, anchor)}集團")
            links = x[x.ks.isin(members) & x.kd.isin(members)]
            basis = "；".join(sorted({f"{lab(r.ks, short_name)}→{lab(r.kd, short_name)}({r.how})"
                                      for r in links.itertuples()}))
            for m in lm:
                group_rows.append(dict(period=ym, node_id=code2node.get(m, m), group_id=gid, group_name=gname,
                                       依據=basis, valid_from=vf[ym], valid_to=vt[ym]))
            comp_rows.append(dict(period=ym, group_id=gid, group_name=gname, n_listed=len(lm),
                                  listed="、".join(f"{m}{short_name.get(m, '')}" for m in lm),
                                  unlisted="、".join(sorted(m[2:] for m in members if m.startswith("H:"))),
                                  basis=basis))
            for a, b in combinations(lm, 2):
                na, nb = sorted((code2node.get(a, a), code2node.get(b, b)))
                sg_rows.append(dict(src=na, dst=nb, src_raw=short_name.get(na, na), dst_raw=short_name.get(nb, nb),
                                    period=ym, group_id=gid, group_name=gname, state=False,
                                    direct=frozenset((a, b)) in direct, valid_from=vf[ym], valid_to=vt[ym]))
        prev = new_prev
        # (g) state ownership, kept apart from business groups: the same government holder holds >= 20% or
        # controls the board (chair / half the non-independent seats) of >= 2 listed companies
        sx = hold[(hold.ym == ym) & (hold.shares > 0) & (hold.htype == "gov") & (hold.section == "parent")
                  & hold.code.isin(listed)]
        sx = sx[(sx.pct >= 20) | sx.chair | ((sx.board_n > 0) & (sx.seats_n * 2 >= sx.board_n))]
        seen = {(r["src"], r["dst"]) for r in sg_rows if r["period"] == ym}   # one same_group row per pair and period
        for holder, part in sx.groupby(sx.holder.map(norm)):
            lm = sorted(set(part.code))
            if len(lm) < 2:
                continue
            gid, gname = f"grp_state_{holder}", f"公股：{holder}"
            basis = "；".join(f"{holder}→{r.code}{short_name.get(r.code, '')}(g "
                             + ("董事長席" if r.chair else f"董事席 {r.seats_n}/{r.board_n}" if r.seats_n * 2 >= r.board_n
                                else "持股") + ("" if pd.isna(r.pct) else f" {r.pct:.1f}%") + ")"
                             for r in part.sort_values("code").itertuples())
            for m in lm:
                group_rows.append(dict(period=ym, node_id=code2node.get(m, m), group_id=gid, group_name=gname,
                                       依據=basis, valid_from=vf[ym], valid_to=vt[ym]))
            comp_rows.append(dict(period=ym, group_id=gid, group_name=gname, n_listed=len(lm),
                                  listed="、".join(f"{m}{short_name.get(m, '')}" for m in lm), unlisted="",
                                  basis=basis))
            for a, b in combinations(lm, 2):
                na, nb = sorted((code2node.get(a, a), code2node.get(b, b)))
                if (na, nb) in seen:   # already tied by a business group (陽明－台航): the groups.csv rows keep both
                    continue
                seen.add((na, nb))
                sg_rows.append(dict(src=na, dst=nb, src_raw=short_name.get(na, na), dst_raw=short_name.get(nb, nb),
                                    period=ym, group_id=gid, group_name=gname, state=True, direct=False,
                                    valid_from=vf[ym], valid_to=vt[ym]))
    pd.DataFrame(comp_rows).to_csv(RAW / "components.csv", index=False, encoding="utf-8")
    pd.concat(link_rows).to_csv(RAW / "links.csv", index=False, encoding="utf-8")
    groups = pd.DataFrame(group_rows, columns=["period", "node_id", "group_id", "group_name", "依據",
                                               "valid_from", "valid_to"])
    groups.to_csv(OUT / "groups.csv", index=False, encoding="utf-8")

    # ---- edges.csv
    out = []
    for r in hold[hold.shares > 0].itertuples():
        dym = r.carried_from or r.ym
        ymm = f"{int(dym[:4]) - 1911}{dym[5:]}"
        src_id = code2node.get(r.src_code, r.src_code)
        dst_id = code2node.get(r.code, r.code) if r.section == "parent" else code2node.get(r.dst_code, r.dst_code)
        has_pct = not pd.isna(r.pct)
        notes = [f"holder_type={r.htype}", f"身分={r.titles}"]
        if r.section == "parent" and r.pct_invalid:
            notes.append(f"持股 {int(r.shares):,} 股大於 {dym} 月底發行股數 {int(r.denom):,}（股數基準不一致，"
                         "疑為分割、面額變更或配股未反映），未算比例")
        elif r.section == "parent":
            notes.append(f"持股 {int(r.shares):,} 股 ÷ {dym} 月底發行股數 {int(r.denom):,}" if has_pct
                         else "該月發行股數查無，未算比例")
        else:
            notes.append(f"金控子公司表（{r.code} 申報），子公司代碼 {r.sub_code}；子公司發行股數未知，未算比例")
        if r.src_how == "short":
            notes.append("src 以去除公司字尾的名稱比對")
        if r.carried_from:
            notes.append(f"{r.ym} 未查詢此公司，沿用 {r.carried_from} 的資料（生效日仍為 {r.ym} 期的 valid_from）")
        page = f"stapap1 {r.code} 資料年月 {ymm}" + (f" 子公司 {r.sub_code}" if r.section == "sub" else "") + f" 第 {r.row + 1} 列"
        out.append(dict(src=src_id, dst=dst_id, src_raw=r.holder, dst_raw=r.company, relation="owns", directed="Y",
                        weight=f"{r.pct:.4f}" if has_pct else "", weight_type="ownership_pct" if has_pct else "",
                        confidence="A", period=r.ym, valid_from=vf[r.ym], valid_to=vt[r.ym],
                        source_type="mops_shareholding", source_ref=f"raw/group/mops/{r.file}", source_page=page,
                        snippet=f"{r.titles}｜{r.holder}｜目前持股 {int(r.shares):,}",
                        extracted_by="rule", verified="none", notes="；".join(notes)))
    for r in sg_rows:
        out.append(dict(src=r["src"], dst=r["dst"], src_raw=r["src_raw"], dst_raw=r["dst_raw"],
                        relation="same_group", directed="N", weight="", weight_type="",
                        confidence="B" if r["direct"] else "C", period=r["period"], valid_from=r["valid_from"],
                        valid_to=r["valid_to"], source_type="mops_shareholding",
                        source_ref="relations/group/groups.csv", source_page=f"{r['group_id']} {r['period']}",
                        snippet="", extracted_by="rule", verified="none",
                        notes=f"{r['group_name']}；" + (
                            "公股：同一政府機關控制兩家（規則 g），不是企業集團，使用前自行決定是否納入" if r["state"]
                            else "兩者間有直接控制或年報明列的關係企業連結（規則 a／b／c／f）" if r["direct"]
                            else "經集團內其他成員、未上市控股公司、互派董監（d）或同一董事長（e）連結")))
    edges = assign_ids(pd.DataFrame(out))
    cols = ["rel_id", "src", "dst", "src_raw", "dst_raw", "relation", "directed", "weight", "weight_type",
            "confidence", "period", "valid_from", "valid_to", "source_type", "source_ref", "source_page",
            "snippet", "extracted_by", "verified", "notes"]
    edges[cols].to_csv(OUT / "edges.csv", index=False, encoding="utf-8")
    print(edges.relation.value_counts().to_string())
    print(f"groups.csv {len(groups)} rows; {groups.group_id.nunique()} group ids")


def assign_ids(edges: pd.DataFrame) -> pd.DataFrame:
    """Keep rel_id stable across rebuilds: reuse the id of an existing row with the same key."""
    def keys(df):
        # same_group rows of one pair can sit in two groups (a business group and a state group): the group id
        # (source_page) is part of the key; any remaining tie gets an occurrence number, so keys are unique
        k = (df.relation + "|" + df.period + "|" + df.src_raw.map(norm) + "|" + df.dst_raw.map(norm)
             + "|" + df.src + "|" + df.dst + "|" + df.source_page.where(df.relation == "same_group", ""))
        return k + "#" + k.groupby(k).cumcount().astype(str)
    known, nxt, used = {}, 1, set()
    old_path = OUT / "edges.csv"
    if old_path.exists():
        old = read_csv(old_path)
        if len(old):
            for k, i in zip(keys(old), old.rel_id):
                if i not in used:   # an id that an older build gave to two rows stays with the first one
                    known[k] = i
                    used.add(i)
            nxt = max(int(i.split("_")[1]) for i in old.rel_id) + 1
    ids = []
    for k in keys(edges.astype(str)):
        if k not in known:
            known[k] = f"GRP_{nxt:06d}"
            nxt += 1
        ids.append(known[k])
    return edges.assign(rel_id=ids).sort_values(["relation", "period", "dst", "src_raw"]).reset_index(drop=True)


if __name__ == "__main__":
    main()
