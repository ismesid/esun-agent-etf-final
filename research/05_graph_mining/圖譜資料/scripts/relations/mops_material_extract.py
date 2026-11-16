"""Turn fetched MOPS details into counterparty records.

  python mops_material_extract.py compile          # raw/mops_material/details.jsonl (candidates with a cached detail)
  python mops_material_extract.py rules            # rule extraction for the standard forms -> extract_rule.jsonl
  python mops_material_extract.py batches [--size 60]   # leftovers -> raw/mops_material/llm/in/batch_NNNN.jsonl
  python mops_material_extract.py assemble batch_0017   # llm/parts/batch_0017.pNN.jsonl -> llm/out/batch_0017.jsonl (checked)

Standard forms handled by rules (single, cleanly separated counterparty only):
  取得或處分資產 form      item「交易相對人及其與公司之關係」/「契約相對人及其與公司之關係」
  資金貸與 form           「接受資金貸與之 (1)公司名稱」
  背書保證 form           「被背書保證之 (1)公司名稱」
Everything else (free text, several counterparties, names mixed with prose) goes to an LLM batch.
LLM output lines are written by Sonnet sub-agents to raw/mops_material/llm/out/<same file name>.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mops_material_common import RAW, cached, roc_to_iso  # noqa: E402

LLM_IN, LLM_OUT = RAW / "llm" / "in", RAW / "llm" / "out"

ITEM = re.compile(r"(?m)^\s*(\d{1,2})[\.．、]")
SUB = re.compile(r"\((\d)\)")


def rec_id(company_id: str, enter_date: str, serial: str) -> str:
    return f"{company_id}_{enter_date}_{serial}"


def clean(s: str) -> str:
    s = s.replace("<br>", "\n").replace("\r", "")
    s = re.sub(r"(?m)^@", "", s)
    return s


def compile_details() -> list[dict]:
    cand = pd.read_csv(RAW / "candidates.csv", dtype=str, keep_default_na=False)
    out = []
    for r in cand.itertuples():
        body = {"companyId": r.company_id, "marketKind": r.market_kind,
                "enterDate": r.enter_date, "serialNumber": str(r.serial)}
        pl = cached("t05st01_detail", body)
        if not pl or pl.get("code") != 200 or not pl["result"]["data"]:
            continue
        d = pl["result"]["data"][0]
        out.append(dict(
            id=rec_id(r.company_id, r.enter_date, r.serial), company_id=r.company_id, node_id=r.node_id,
            tier=r.tier, company_name=r.company_name, market_kind=r.market_kind, enter_date=r.enter_date,
            serial=r.serial, date=roc_to_iso(d[1]) or r.date, time=d[2].strip(),
            subject=re.sub(r"\s*\n\s*", "", d[6].replace("\r", "")).strip(), clause=d[7].strip(),
            fact_date=d[8].strip(), category=r.category, object_class=r.object_class, priority=r.priority,
            text=clean(d[9])))
    with open(RAW / "details.jsonl", "w", encoding="utf-8") as f:
        for x in out:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(f"details compiled: {len(out)} of {len(cand)} candidates")
    return out


def load_details() -> list[dict]:
    with open(RAW / "details.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def items(text: str) -> list[tuple[str, str]]:
    """Split a numbered form into (heading, content). Heading ends at the first colon after the number."""
    starts = [m.start() for m in ITEM.finditer(text)]
    out = []
    for i, s in enumerate(starts):
        chunk = text[s: starts[i + 1] if i + 1 < len(starts) else len(text)]
        chunk = ITEM.sub("", chunk, count=1)
        m = re.search(r"[:：]", chunk)
        if not m:
            out.append((chunk.strip(), ""))
            continue
        out.append((re.sub(r"\s+", "", chunk[: m.start()]), chunk[m.end():].strip()))
    return out


def find(its: list[tuple[str, str]], *keys: str) -> str | None:
    for h, c in its:
        if any(k in h for k in keys):
            return c
    return None


CUR = {"新台幣": "TWD", "新臺幣": "TWD", "台幣": "TWD", "臺幣": "TWD", "NT$": "TWD", "NTD": "TWD", "TWD": "TWD",
       "美金": "USD", "美元": "USD", "USD": "USD", "US$": "USD", "日幣": "JPY", "日圓": "JPY", "日元": "JPY",
       "JPY": "JPY", "歐元": "EUR", "EUR": "EUR", "人民幣": "CNY", "RMB": "CNY", "CNY": "CNY", "韓圜": "KRW",
       "韓元": "KRW", "韓幣": "KRW", "KRW": "KRW", "港幣": "HKD", "港元": "HKD", "HKD": "HKD", "新加坡幣": "SGD",
       "新幣": "SGD", "SGD": "SGD", "泰銖": "THB", "THB": "THB", "越南盾": "VND", "VND": "VND", "印尼盾": "IDR",
       "馬幣": "MYR", "令吉": "MYR", "英鎊": "GBP", "GBP": "GBP", "瑞士法郎": "CHF", "澳幣": "AUD", "AUD": "AUD",
       "披索": "PHP", "盧比": "INR", "加幣": "CAD"}
_CUR_RX = "|".join(sorted((re.escape(k) for k in CUR), key=len, reverse=True))
AMOUNT = re.compile(rf"(?P<cur>{_CUR_RX})?\s*(?P<num>[0-9][0-9,]*(?:\.[0-9]+)?)\s*"
                    rf"(?P<mult>百萬|千萬|億|萬|仟|千)?\s*(?P<cur2>元|圓|{_CUR_RX})?")
MULT = {"百萬": 1e6, "千萬": 1e7, "億": 1e8, "萬": 1e4, "仟": 1e3, "千": 1e3}


def parse_amount(s: str | None, unit_hint: float = 1.0) -> tuple[float | None, str]:
    """Largest money amount in s that is not a per-unit price. Returns (value, ISO currency)."""
    if not s:
        return None, ""
    best = None
    for m in AMOUNT.finditer(s):
        cur, num, mult, cur2 = m.group("cur"), m.group("num"), m.group("mult"), m.group("cur2")
        if not cur and not cur2:
            continue
        if re.search(r"(每股|每單位|面額|單價|每坪|每平方|淨值|每)\S{0,4}$", s[max(0, m.start() - 8): m.start()]):
            continue
        try:
            v = float(num.replace(",", ""))
        except ValueError:
            continue
        v *= MULT[mult] if mult else unit_hint
        code = CUR.get(cur or "", "") or (CUR.get(cur2, "") if cur2 not in ("元", "圓") else "")
        if not code:
            code = "TWD" if not re.search(_CUR_RX, s[max(0, m.start() - 6): m.start()]) else ""
        if best is None or v > best[0]:
            best = (v, code)
    return best if best else (None, "")


GROUP = re.compile(r"子公司|孫公司|母公司|聯屬公司|關係企業|同一母公司|兄弟公司|轉投資|100%持有|百分之百|"
                   r"直接持有|間接持有|持股\s*\d|曾孫公司|採權益法|關聯企業|控制公司|從屬公司")
NOT_RELATED = re.compile(r"非關係人|非實質關係人|非利害關係人|無關係|無特殊關係|非屬關係人|^無$|；無$|;無$|無。$")


def relation_text(s: str) -> tuple[str, str, str]:
    """Return (relation text, intra_group Y/N/?, related_party Y/N/?)."""
    t = s.strip()
    if GROUP.search(t):
        return t, "Y", "Y"
    if NOT_RELATED.search(t):
        return t, "N", "N"
    if re.search(r"關係人", t):
        return t, "?", "Y"
    return t, "?", "?"


SPLIT_NAME = re.compile(r"[、，,；;及與和\n]|等廠商|等公司")
COMPANY_TAIL = re.compile(r"(股份有限公司|有限公司|公司|Inc\.?|INC\.?|Ltd\.?|LTD\.?|Limited|LIMITED|Corporation|"
                          r"CORPORATION|Corp\.?|CORP\.?|Co\.,?\s*Ltd\.?|B\.V\.|GmbH|AG|S\.A\.|Pte\.?\s*Ltd\.?|"
                          r"分公司|銀行|PLC|plc|LLC|L\.L\.C\.|N\.V\.|Oyj?|AB|SE|SAS|S\.p\.A\.|K\.K\.|Pty\.? Ltd\.?)\s*$")


def single_party(content: str) -> tuple[str, str] | None:
    """Content of a 相對人 item -> (name, relation text) when it is one clean company name; else None."""
    c = content.strip()
    if not c or re.fullmatch(r"(不適用|無|N/?A)[。.]?", c):
        return None
    c = re.sub(r"[「」『』]", "", c).replace("　", " ")
    lines = [x.strip() for x in c.split("\n") if x.strip()]
    first, rest = lines[0], " ".join(lines[1:])
    # A second company name anywhere after the first line means several parties -> LLM.
    if re.search(r"公司|Limited|LIMITED|Ltd|LTD|Inc\b|INC\b|Corp|CORP|GmbH|B\.V\.", rest) and not re.match(
            r"^(與.{0,6}關係|關係|為|係|屬)", rest):
        return None
    # "名稱；關係" / "名稱—關係" / "名稱(關係…)" on one line
    m = re.match(r"^(.+?)\s*(?:[—－─]+|--|[；;，,]|[（(])\s*((?:與|為|係|屬|本公司|子公司|孫公司|母公司|非|無|關係|"
                 r"聯屬|採權益法|被投資|關聯|持股|同一).*?)[）)]?$", first)
    name, rel = (m.group(1), m.group(2)) if m else (first, "")
    m2 = re.match(r"^(.{2,40}?)(?:為|係)(.*(?:子公司|母公司|孫公司|關係|持股|聯屬|權益法).*)$", name)
    if m2:
        name, rel = m2.group(1), (m2.group(2) + " " + rel).strip()
    if re.match(r"^[^：:]{1,8}[：:]", name) and not re.match(r"^(交易相對人|契約相對人|相對人|公司名稱)", name):
        return None                                   # "主體工程：甲公司" style lists -> LLM
    name = re.sub(r"^(交易相對人|契約相對人|相對人|公司名稱)[:：]?", "", name).strip(" 　:：")
    last = re.split(r"[-－—]+", name)[-1].strip()     # "「富邦一號…基金」之管理機構-富邦建築經理股份有限公司"
    if last != name and COMPANY_TAIL.search(last) and len(last) >= 4:
        name = last
    rel = (rel + " " + rest).strip()
    rel = re.sub(r"^(與.{0,6}關係人?|關係)\s*[:：]", "", rel).strip()
    if not COMPANY_TAIL.search(name) or len(name) > 60 or len(name) < 3:
        return None
    if re.fullmatch(r"(母子|子|孫|母|本|關係|兄弟|聯屬|關聯|其|該)?(公司|企業)", name) or re.match(r"^(本公司|子公司|母公司)", name):
        return None
    if re.search(r"[、，；;：:]|,(?!\s*(Ltd|LTD|Inc|INC|S\.A|Limited))|等廠商|等公司|及.{2,}公司", name):
        return None
    return name, rel


def rule_asset(d: dict) -> list[dict] | None:
    its = items(d["text"])
    cp = find(its, "交易相對人及其與公司之關係", "契約相對人及其與公司之關係", "交易相對人及其與本公司之關係")
    if cp is None:
        return None
    sp = single_party(cp)
    if sp is None:
        return None
    name, rel = sp
    target = find(its, "標的物之名稱及性質", "契約種類", "標的物名稱") or ""
    amt_src = find(its, "交易總金額", "交易數量", "契約主要內容", "交易金額") or ""
    unit = 1e3 if re.search(r"仟元|千元", amt_src[:40]) else 1.0
    amount, cur = parse_amount(amt_src, unit)
    rp_flag = find(its, "本次交易為關係人交易") or ""
    rel_text, grp, relp = relation_text(rel)
    if rp_flag.strip().startswith("是"):
        relp = "Y"
    elif rp_flag.strip().startswith("否") and relp == "?":
        relp = "N"
        if grp == "?":
            grp = "N"
    subj = d["subject"] + " " + target
    sells = bool(re.search(r"處分|出售|賣出|讓售|出租|標售", d["subject"])) and not re.search(r"取得|購|訂購|採購", d["subject"])
    return [dict(name=name, relation_to_company=rel_text, intra_group=grp, related_party=relp,
                 role="buyer" if sells else "seller", subtype="", target=target.strip()[:120],
                 amount=amount, currency=cur, amount_text=amt_src.strip()[:120],
                 snippet=cp.strip()[:160], terminated=False, subject_text=subj)]


def rule_loan_guarantee(d: dict) -> list[dict] | None:
    t = d["text"]
    if "接受資金貸與之" in t:
        kind, role = "資金貸與", "borrower"
        rel_key = "與資金貸與他人公司之關係"
        amt_keys = ("本次新增資金貸與之金額", "迄事實發生日止資金貸與餘額")
    elif "被背書保證之" in t:
        kind, role = "背書保證", "guaranteed"
        rel_key = "與提供背書保證公司之關係"
        amt_keys = ("本次新增背書保證之金額", "迄事實發生日止背書保證餘額")
    else:
        return None
    m = re.search(r"\(1\)\s*公司名稱\s*[:：]\s*(.+)", t)
    if not m:
        return None
    name = m.group(1).strip()
    if re.search(r"[、，,；;]", name) or len(name) < 2:
        return None
    rm = re.search(re.escape(rel_key) + r"\s*[:：]\s*(.*?)(?=\n\s*\(\d\)|\n\s*\d\.)", t, re.S)
    rel = re.sub(r"\s+", "", rm.group(1)) if rm else ""
    amount, cur = None, ""
    for k in amt_keys:
        am = re.search(re.escape(k) + r"\s*(\((仟|千)元\))?\s*[:：]\s*([0-9,\.]+)", t)
        if am:
            unit = 1e3 if am.group(2) else 1.0
            try:
                v = float(am.group(3).replace(",", "")) * unit
            except ValueError:
                continue
            if v > 0:                       # 0 new amount (額度展期) -> fall back to the outstanding balance
                amount, cur = v, "TWD"
                break
    rel_text, grp, relp = relation_text(rel)
    return [dict(name=name, relation_to_company=rel_text, intra_group=grp, related_party=relp,
                 role=role, subtype=kind, target="", amount=amount, currency=cur,
                 amount_text=(am.group(0) if amount is not None else "")[:120],
                 snippet=m.group(0).strip()[:160], terminated=False, subject_text=d["subject"])]


def run_rules() -> None:
    det = load_details()
    done, left = [], []
    for d in det:
        res = rule_loan_guarantee(d)
        if res is None:
            res = rule_asset(d)
        if res is None:
            left.append(d["id"])
            continue
        for r in res:
            done.append({"id": d["id"], **r})
    with open(RAW / "extract_rule.jsonl", "w", encoding="utf-8") as f:
        for x in done:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    (RAW / "llm_queue.txt").write_text("\n".join(left), encoding="utf-8")
    print(f"rule-extracted: {len({x['id'] for x in done})} announcements; to LLM: {len(left)}")


BOILER = re.compile(
    r"專業估價|估價師|估價報告|經紀人及經紀費用|表示異議之董事|監察人承認|會計師意見|前次移轉之所有人|"
    r"最近五年內所有權人|預計處分利益|第十五條規定|第十六條規|向關係人取得不動產|董事會通過日期|"
    r"與交易金額比較有重大差異|尚未取得估價報告|限定價格")


def trim(text: str, limit: int = 2500) -> str:
    """Drop boilerplate items of the asset form so the LLM reads only what matters."""
    its = items(text)
    if len(its) >= 8:
        keep = [f"{h}:{c}" for h, c in its if not BOILER.search(h)]
        text = "\n".join(keep)
    text = re.sub(r"\n{2,}", "\n", text)
    return text[:limit]


# ---------------------------------------------------------------- subject-only fallback
# Used only for candidates whose detail was not fetched (time budget). The subject often names the
# counterparty, e.g. "代子公司日月光半導體製造(股)公司公告取得帆宣系統科技股份有限公司供營業用之廠務設備或工程".
NAME_RX = (r"([\u4e00-\u9fffA-Za-z0-9&()（）．.,'\- ]{2,60}?(?:股份有限公司|有限公司|\(股\)公司|（股）公司|公司|"
           r"Co\.,?\s*Ltd\.?|CO\.,?\s*LTD\.?|Ltd\.?|LTD\.?|Limited|LIMITED|Inc\.?|INC\.?|Corporation|CORPORATION|"
           r"Corp\.?|CORP\.?|B\.V\.|GmbH|Pte\.?\s*Ltd\.?|PTE\.?\s*LTD\.?|N\.V\.)(?!債))")
SUBJ_PATTERNS = [
    (re.compile(r"(?:取得|向|訂購|採購|購買|購入)[「『\"“”]?" + NAME_RX + r"(?=[」』\"”，,。\s]|$|之|供|所|發行|股權|股份|"
                r"普通股|特別股|公司債|無擔保|有擔保|次順位|機器|設備|廠務|使用權|不動產|土地|廠房|營業)"), "seller"),
    (re.compile(r"(?:處分|出售|讓售|賣).{0,30}?(?:予|給)" + NAME_RX), "buyer"),
    (re.compile(r"(?:與|和)" + NAME_RX + r"(?:簽訂|簽署|簽約|締結|策略|合作|合資|共同|結盟|技術|授權)"), "partner"),
    (re.compile(r"(?:對|為)" + NAME_RX + r"(?:之)?(?P<kind>資金貸與|背書保證)"), "borrower_or_guaranteed"),
]


def subject_party(d: dict) -> list[dict]:
    subj = re.sub(r"^.{0,40}?代.{0,60}?公告", "", d["subject"])
    out = []
    for rx, role in SUBJ_PATTERNS:
        m = rx.search(subj)
        if not m:
            continue
        raw = m.group(1)
        intra = "Y" if re.match(r"^(子公司|孫公司|母公司|關係企業)", raw) or subj[max(0, m.start(1) - 3): m.start(1)].endswith(
            ("子公司", "孫公司", "母公司")) else "?"
        name = re.sub(r"^(本公司|子公司|孫公司|母公司|其|之)", "", raw).strip(" ，,、「」『』\"“”")
        if len(name) < 4 or re.search(r"本公司|子公司$|^公司$|背書|保證|貸與|公開發行|符合|餘額|金額|規定|準則|處理|"
                                      r"依|達|公告|董事會|決議|資產|事項|相關", name):
            continue
        if role == "borrower_or_guaranteed":
            role = "borrower" if m.group("kind") == "資金貸與" else "guaranteed"   # the word right after the name
        names = [x.strip() for x in re.split(r"及|、|與|和", name)]
        if len(names) < 2 or any(len(x) < 4 for x in names):
            names = [name]
        for nm in names:
            out.append(dict(name=nm, relation_to_company="未載明" if intra == "?" else "子公司（主旨）",
                            intra_group=intra, related_party="?" if intra == "?" else "Y", role=role,
                            subtype="", target="", amount=None, currency="", amount_text="",
                            snippet=d["subject"][:160], terminated=bool(re.search(r"終止|解除|解約", subj)),
                            subject_text=d["subject"], from_subject=True))
        break
    return out


LLM_PROMPT = """你是台灣上市櫃公司「重大訊息」的資訊抽取員。輸入檔每行一則公告（JSON：id、company＝發布公司代號與簡稱、date、subject＝主旨、clause＝符合條款、text＝內文）。
任務：找出公告中「具名的交易相對人／合作對象」，每則輸出一行 JSON 到輸出檔（行數＝輸入行數，順序相同，不可遺漏）。

輸出格式（單行 JSON，UTF-8，不要 markdown）：
{"id": "<原 id>", "parties": [ {
  "name": "相對人名稱，逐字照抄原文（含「股份有限公司」等），不要翻譯或改寫",
  "actor": "發布公司這一方實際簽約／交易的主體：『本公司』或子公司名稱（如「代子公司富邦人壽公告」→ 富邦人壽）",
  "relation_to_company": "原文對雙方關係的描述，逐字或精簡照抄；沒寫就填「未載明」",
  "intra_group": "Y＝相對人是發布公司的子公司／孫公司／母公司／兄弟公司／採權益法被投資公司等集團內；N＝原文寫非關係人或無關係；?＝未載明",
  "related_party": "Y＝原文寫是關係人或關係人交易；N＝原文寫否／非關係人；?＝未載明",
  "role": "相對人的角色（相對於發布公司）：seller（相對人賣給／供應發布公司，含設備商、承包商、服務商）| buyer（相對人向發布公司買）| borrower（發布公司貸款給相對人）| lender（相對人貸款給發布公司，如銀行）| guaranteed（發布公司為相對人背書保證）| guarantor | partner（策略聯盟、合資、共同開發的夥伴）| licensor（相對人授權技術給發布公司）| licensee | investee（發布公司取得／處分其股權的標的公司）| other",
  "subtype": "設備採購 | 原物料採購 | 系統或服務採購 | 工程承攬 | 不動產買賣 | 租賃 | 股權交易 | 有價證券 | 資金貸與 | 背書保證 | 策略聯盟 | 合資 | 技術授權 | 銷售合約 | 併購 | 其他",
  "supply": true 或 false（只有在明確是營運用的商品或服務買賣才 true：設備、原物料、零組件、系統、委外製造、銷售訂單、IT／電信服務，以及廠務設備、無塵室、機電系統、製程設備的採購與安裝。不動產、建築物新建或裝修工程（營造）、租賃、有價證券、股權、借貸、背書保證、合資一律 false）,
  "target": "交易標的簡述（40 字內）",
  "amount": 交易總金額的數字（以元為單位；「億」「萬」「仟元」要換算；每股價格或單價不算；沒有就 null）,
  "currency": "TWD | USD | JPY | EUR | CNY | KRW | HKD | ...；沒有金額就空字串",
  "amount_text": "原文金額片段（40 字內）",
  "terminated": true 或 false（公告是終止、解除、取消與該相對人的合約或合作才 true）,
  "snippet": "原文中含相對人名稱的片段，逐字照抄，160 字內"
} ], "note": "選填，簡短說明疑點"}

規則：
1. 只收「具名」的公司或機構。匿名（某客戶、國內大廠、A 公司）、自然人、未寫名稱者不收。發布公司本身與 actor 自己不是相對人。
2. 一則可有多個相對人，各寫一筆；「等廠商」之前列出的名稱逐一收錄。
3. 合併案：被合併或合併對象列為相對人，subtype＝併購。股權交易：賣方或發行公司列為相對人，若同一家同時是賣方與標的，role 用 investee。
4. 主管機關（金管會、法院、檢調、國稅局等）、會計師、估價師、律師、承銷商、經紀人不是交易相對人，不收。訴訟對手不收（parties 留空，note 寫「訴訟」）。
5. 公告若只是董事會授權、會計變更、說明報導等、沒有具體交易相對人，parties 為空陣列 []。
6. 不要推測原文沒有的資訊；金額、關係都以原文為準。
7. 完成後確認輸出檔行數與輸入檔相同，每行都是合法 JSON。
"""


def write_batches(size: int, max_priority: int) -> None:
    """Only announcements with priority <= max_priority go to the LLM (token budget); the rest fall back
    to the subject-only parser in mops_material_build.py."""
    det = {d["id"]: d for d in load_details() if int(d["priority"]) <= max_priority}
    queue = [i for i in (RAW / "llm_queue.txt").read_text(encoding="utf-8").split("\n") if i]
    LLM_IN.mkdir(parents=True, exist_ok=True)
    LLM_OUT.mkdir(parents=True, exist_ok=True)
    already = set()
    for p in list(LLM_IN.glob("batch_*.jsonl")):
        for line in p.read_text(encoding="utf-8").splitlines():
            already.add(json.loads(line)["id"])
    todo = [det[i] for i in queue if i in det and i not in already]
    n0 = len(list(LLM_IN.glob("batch_*.jsonl")))
    for k in range(0, len(todo), size):
        with open(LLM_IN / f"batch_{n0 + k // size + 1:04d}.jsonl", "w", encoding="utf-8") as f:
            for d in todo[k: k + size]:
                f.write(json.dumps(dict(id=d["id"], company=f'{d["company_id"]} {d["company_name"]}',
                                        date=d["date"], subject=d["subject"], clause=d["clause"],
                                        text=trim(d["text"])), ensure_ascii=False) + "\n")
    (RAW / "llm" / "PROMPT.txt").write_text(LLM_PROMPT, encoding="utf-8")
    print(f"new LLM items: {len(todo)} in {(len(todo) + size - 1) // size} batches (start at {n0 + 1})")


def verify(batch: str) -> None:
    """Check an LLM output file: same line count and id order as its input, every line valid JSON."""
    a = (LLM_IN / f"{batch}.jsonl").read_text(encoding="utf-8").splitlines()
    o = (LLM_OUT / f"{batch}.jsonl").read_text(encoding="utf-8").splitlines()
    bad = []
    for k, (x, y) in enumerate(zip(a, o)):
        try:
            if json.loads(x)["id"] != json.loads(y)["id"]:
                bad.append(k)
        except (json.JSONDecodeError, KeyError):
            bad.append(k)
    print(f"{batch}: in={len(a)} out={len(o)} bad_lines={bad[:10]} OK={len(a) == len(o) and not bad}")


PART_SIZE = 15                       # input lines per part file written by a sub-agent


def assemble(batch: str) -> bool:
    """Sub-agents write llm/parts/<batch>.pNN.jsonl (NN = 1-based chunk of PART_SIZE input lines).
    Merge them into llm/out/<batch>.jsonl only if every part exists, has one valid JSON line per input line
    and the ids match the input in order. Prints what is missing otherwise (the agent can be re-run for it)."""
    a = (LLM_IN / f"{batch}.jsonl").read_text(encoding="utf-8").splitlines()
    ids = [json.loads(x)["id"] for x in a]
    n_parts = (len(ids) + PART_SIZE - 1) // PART_SIZE
    merged, problems = [], []
    for k in range(1, n_parts + 1):
        want = ids[(k - 1) * PART_SIZE: k * PART_SIZE]
        p = LLM_OUT.parent / "parts" / f"{batch}.p{k:02d}.jsonl"
        if not p.exists():
            problems.append(f"p{k:02d} missing")
            continue
        got = [x for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
        try:
            gid = [json.loads(x)["id"] for x in got]
            for x in got:
                assert isinstance(json.loads(x).get("parties"), list)
        except (json.JSONDecodeError, KeyError, AssertionError):
            problems.append(f"p{k:02d} invalid JSON or no parties list")
            continue
        if gid != want:
            problems.append(f"p{k:02d} ids differ (in={len(want)} out={len(gid)})")
            continue
        merged += got
    if problems:
        print(f"{batch}: NOT assembled -> " + "; ".join(problems))
        return False
    LLM_OUT.mkdir(parents=True, exist_ok=True)
    (LLM_OUT / f"{batch}.jsonl").write_text("\n".join(merged) + "\n", encoding="utf-8")
    print(f"{batch}: assembled {len(merged)} lines from {n_parts} parts")
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["compile", "rules", "batches", "verify", "assemble"])
    ap.add_argument("batch", nargs="?", default="")
    ap.add_argument("--size", type=int, default=60)
    ap.add_argument("--max-priority", type=int, default=4)
    a = ap.parse_args()
    if a.cmd == "compile":
        compile_details()
    elif a.cmd == "rules":
        run_rules()
    elif a.cmd == "verify":
        verify(a.batch)
    elif a.cmd == "assemble":
        assemble(a.batch)
    else:
        write_batches(a.size, a.max_priority)


if __name__ == "__main__":
    main()
