"""Rule-based extraction of affiliates / major shareholders / cross-holdings from the located pages.

Sections (pages from raw/annual_report_rel/locate.csv, found by annual_report_10_locate.py):
  shareholders : 持股比例占前十名之股東 / 主要股東名單 -> entity holds the reporter, pct = its % of the reporter
  crossholding : 綜合持股比例 table -> reporter holds the entity, pct_direct = 本公司投資 %, pct_combined = 綜合投資 %
  affiliates   : 關係企業組織圖 / 各關係企業基本資料 -> member of the reporter's 關係企業 (direction not stated by rule)

Pages whose text layer is garbled (broken font map) cannot be read by rule; their rows come from the LLM
pass (raw/annual_report_rel/llm/aff/*.tsv, read from page images) and are merged here.

Output: relations/annual_report/affiliates.csv
Run: python -u annual_report_20_affiliates.py
"""
import csv
import re
import sys
from collections import defaultdict
from functools import lru_cache

from annual_report_common import (EXTRACTED_BY, OUTDIR, RAW, norm, pages, read_csv, reports, resolve,
                                  write_csv)

sys.path.insert(0, str(RAW.parents[1] / "scripts" / "relations"))
from annual_report_10_locate import GARBLE, HAN, garbled  # noqa: E402


def garble_share(t):
    w, h = len(GARBLE.findall(t)), len(HAN.findall(t))
    return w / (h + w) if h + w else 0.0

SUFFIX = (r"(股份有限公司|有限責任公司|有限公司|[\(（]股[\)）]公司|股份公司|公司|株式會社|株式会社|基金會|銀行|"
          r"Co\.?,?\s*Ltd\.?|Company\s+Limited|Ltd\.?|Limited|Inc\.?|Incorporated|Corporation|Corp\.?|L\.?L\.?C\.?|"
          r"GmbH|B\.\s?V\.?|S\.\s?A\.?|N\.\s?V\.?|Pte\.?\s*Ltd\.?|Sdn\.?\s*Bhd\.?|PLC|plc|AG|S\.R\.L\.|Holdings?|LP|L\.P\.)")
END_SUFFIX = re.compile(SUFFIX + r"\s*$", re.I)
GOV = re.compile(r"^(行政院.{0,12}(委員會|管理會)|(經濟|財政|交通|國防|內政|教育|勞動)部|國軍退除役官兵輔導委員會|.{2,4}(縣|市)政府)$")
NOTE = re.compile(r"[\(（]\s*(註|Note)\s*[\d一二三四五六七八九十A-Za-z]*\s*[\)）]|註\s*[\d一二三四五六七八九十]+|\*+")
TAIL = re.compile(r"\s*(負責人|代表人|法定代理人)\s*[:：].*$")
NUMLIKE = re.compile(r"^[\-－—–\s]*$|^[\d,\.\s%％\-()（）]+$|^不適用|^\d+\.\d+\.\d+$|^\(?註")
PCT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*[%％]|^(\d{1,3}\.\d+)$")
STOP_START = re.compile(r"^(本|該|各|其|與|之|對|係|為|由|經|及|從屬|控制|子|孫|母|分|總|投資|關係|上列|上述|註|單位|日期|合計|小計|"
                        r"直接|間接|透過|含|以|如|即|於|在|就|依|按|有|無|未|非|擬|已|將|公司|股份|名稱|企業名稱|轉投資|長期投資)")
EXCL = re.compile(r"(受託|保管|託管|專戶|信託|該公司|被投資|退休|退撫|撫卹|勞保|勞退|保險基金|投資基金|證券投資信託基金|ETF|指數|共同基金|"
                  r"集保|庫藏|員工持股|持股會|福利委員會)")
HEADER_WORDS = re.compile(r"(設立日期|實收資本額|主要營業|地址|持股比例|股數|名稱|項目|單位|期間|董事|監察人|經理人|姓名)")


GENERIC_EN = {"company", "corp", "corp.", "corporation", "inc", "inc.", "ltd", "ltd.", "limited", "holding", "holdings",
              "trading", "distribution", "manufacturing", "manufacturing,", "international", "consultant", "philippines",
              "group", "co", "co.,", "co.", "technology", "investment", "services", "llc", "pte"}
GENERIC_ZH = re.compile(r"^(英屬維京群島|英屬維爾京群島|英屬|開曼|薩摩亞|納閩島?|香港|中國|維京|新加坡|美國|日本|上海|深圳|大陸|台灣|臺灣|國際)*"
                        r"(控股|投資|國際|事業|管理|顧問|科技|實業|企業|開發|貿易|物流|服務|製造|生活)+$")
DESC = re.compile(r"(等|業務|製造業|零售|批發|買賣|之製造|及銷售|加工)")


PLACE = (r"(江蘇|上海|北京|廣州|深圳|蘇州|昆山|天津|重慶|浙江|山東|福建|廈門|東莞|惠州|中山|南京|武漢|成都|香港|寧波|"
         r"無錫|青島|大連|西安|合肥|江西|湖南|湖北|河北|河南|安徽|四川|雲南|廣東|廣西|遼寧|吉林|黑龍江|陝西|山西|海南|貴州|"
         r"越南|泰國|新加坡|日本|美國|英屬|開曼|薩摩亞)")
DESC_PREFIX = re.compile(r"^.{0,10}?(服務|業務|諮詢|貿易|買賣|製造|銷售|開發|研發|管理|顧問|加工|零售|批發|代理|投資業|物流)(?=" + PLACE + ")")


def clean(s):
    s = NOTE.sub("", s)
    s = TAIL.sub("", s)
    s = re.sub(r"^\(?\d{1,3}[\.\)、\s]+(?=\D)", "", s.strip())                     # leading row number '63 ', '2.'
    s = re.sub(r"^(LTDA?|LTD|INC|CO|CORP|LLC)\.?\s*(?=[一-鿿])", "", s, flags=re.I)  # tail of the previous English cell
    s = re.sub(r"^司(?=[一-鿿]{2})", "", s)                                          # '...有限公' + '司…' split
    m = DESC_PREFIX.match(s)                                                         # 主要營業項目 cell glued in front
    if m:
        s = s[m.end():]
    s = re.sub(r"(及其?子公司|暨子公司)$", "", s.strip())
    s = re.sub(r"\s+", " ", s).strip(" ：:、，,;；-–—")
    return s


def is_entity(s):
    if not s or len(s) > 70 or len(s) < 3 or s[0] in "(（" or GARBLE.search(s):
        return False
    if re.search(r"[。：:；;]", s) or HEADER_WORDS.search(s) or EXCL.search(s) or re.search(r"之(控制|從屬)公司$", s):
        return False
    if GOV.match(s):
        return True
    m = END_SUFFIX.search(s)
    if not m:
        return False
    core = s[: m.start()].strip(" ,")
    if len(re.sub(r"[^\w一-鿿]", "", core)) < 2:
        return False
    if STOP_START.match(s):
        return False
    if re.search(r"[一-鿿]", s) and re.search(r"\d{3,}", s):
        return False
    # fragments of names broken across org-chart boxes / table cells
    if DESC.search(core):
        return False
    zh_core = re.sub(r"[\(（][^\)）]*[\)）]", "", core)
    if re.search(r"[一-鿿]", zh_core) and not re.search(r"[A-Za-z]{3,}", zh_core):
        zh_only = re.sub(r"[^一-鿿]", "", zh_core)
        if len(zh_only) < 3 or GENERIC_ZH.match(zh_only):
            return False
    elif not re.search(r"[一-鿿]", s):
        toks = s.split()
        if s[:1].islower() or (len(toks) <= 2 and toks[0].lower() in GENERIC_EN):
            return False
    return True


SH_HEAD = re.compile(r"^(?!註)\S{0,12}(前十名之?股東.{0,6}(相互|關係)|主要股東名單|主要股東資訊|百分之五以上之?股東)")
XH_HEAD = re.compile(r"綜合持股")
AF_HEAD = re.compile(r"(關係企業組織圖|關係企業基本資料|關係企業概況)")
IGN_HEAD = re.compile(r"(法人股東之主要股東|法人之主要股東|法人股東名稱|股本來源|每股市價|股利政策|各關係企業董事|各關係企業營運概況|"
                      r"整體關係企業經營業務|推定為有控制|董事.{0,8}資料|經理人.{0,6}資料)")


def heading_of(flat):
    if IGN_HEAD.search(flat):
        return "ignore"
    if XH_HEAD.search(flat):
        return "crossholding"
    if AF_HEAD.search(flat):
        return "affiliates"
    if SH_HEAD.search(flat):
        return "shareholders"
    return None


NAME_NUM = re.compile(r"^(.+?" + SUFFIX + r")\s+([\d][\d,\.%\s\-（）()]*)$", re.I)


def lines_of(text):
    out = []
    for l in text.splitlines():
        l = l.strip()
        if not l:
            continue
        m = NAME_NUM.match(l)
        if m and len(m.group(1)) <= 60 and not re.search(r"\d", m.group(1)):
            out.extend([m.group(1).strip(), m.group(2).strip()])      # name cell + number cell
        else:
            out.append(l)
    return out


def entities_with_numbers(lines):
    """lines: [(text, tag)]. Return [(name, [tokens that follow until the next entity], section)]."""
    out, i, n = [], 0, len(lines)
    while i < n:
        first = lines[i][0]
        cand, j = clean(first), i
        if not is_entity(cand) and not re.search(r"\d", first) and not NUMLIKE.match(first) and len(cand) <= 45:
            # a name broken over up to 3 lines ('匯豐（台灣）商業銀行股份有' + '限公司', 'Manufacturing,' + 'Inc.');
            # never glue a cell onto a line that is already a complete name by itself
            k = i
            while k + 1 < n and k - i < 2:
                nxt_raw = lines[k + 1][0]
                nxt = clean(nxt_raw)
                if NUMLIKE.match(nxt_raw) or re.search(r"\d{2,}", nxt_raw) or is_entity(nxt):
                    break
                sep = " " if re.search(r"[A-Za-z,\.]$", cand) and re.match(r"[A-Za-z(]", nxt) else ""
                cand, k = cand + sep + nxt, k + 1
                if is_entity(cand):
                    j = k
                    break
        if is_entity(cand):
            nums, m = [], j + 1
            while m < n and m - j <= 14 and not is_entity(clean(lines[m][0])):
                nums.append(lines[m][0])
                m += 1
            out.append((cand, nums, lines[i][1]))
            i = j + 1
        else:
            i += 1
    return out


def first_pct_index(tokens):
    """index (in whitespace tokens) of the first percentage-like token"""
    i = 0
    for t in tokens:
        for tok in t.split():
            if re.match(r"^[\(（]?(\d{1,3}(?:\.\d+)?)[%％]", tok) or re.fullmatch(r"(\d{1,3}\.\d+)", tok):
                return i
            i += 1
    return None


def pcts(tokens):
    """percentages in the cells after a name, token by token ('46,687,859 34.84%' -> 34.84)"""
    vals = []
    for t in tokens:
        for tok in t.split():
            m = re.match(r"^[\(（]?(\d{1,3}(?:\.\d+)?)[%％]", tok) or re.fullmatch(r"(\d{1,3}\.\d+)", tok)
            if m and 0 <= float(m.group(1)) <= 100:
                vals.append(float(m.group(1)))
    return vals


PRIORITY = ("affiliates", "crossholding", "shareholders")
REL = {"shareholders": "主要股東（前十名／主要股東名單）", "crossholding": "轉投資事業（綜合持股比例表）",
       "affiliates": "關係企業（組織圖／基本資料）"}
DIRN = {"shareholders": "holds_reporter", "crossholding": "held_by_reporter", "affiliates": "unclear"}


@lru_cache(maxsize=1)
def listed_rx():
    pats = set()
    for r in read_csv(RAW.parents[1] / "ref" / "name_dict.csv"):
        core = re.sub(r"(股份有限公司|有限公司)$", "", r["name_full"].replace(" ", ""))
        if len(core) >= 3:
            pats.update({core + "股份有限公司", core + "(股)公司", core + "（股）公司"})
            if "臺" in core:
                c2 = core.replace("臺", "台")
                pats.update({c2 + "股份有限公司", c2 + "(股)公司", c2 + "（股）公司"})
    return re.compile("|".join(re.escape(x) for x in sorted(pats, key=len, reverse=True)))


def rule_rows():
    loc = defaultdict(lambda: defaultdict(set))
    for r in read_csv(RAW / "locate.csv"):
        if r["section"] in PRIORITY and r["pages"]:
            for p in r["pages"].split(";"):
                loc[(r["code"], r["report_year"])][int(p)].add(r["section"])
    rows, garbled_pages = [], []
    for (code, ry), pmap in sorted(loc.items()):
        pg = pages(code, ry)
        tagged, prev = [], None
        for p in sorted(pmap):
            text = pg[p - 1]
            secs = pmap[p]
            # after 05_repair a page keeps a few undecodable glyphs; parse it unless they are > 15% of its characters
            # (names that still contain such a glyph are dropped in is_entity); worse pages are read from the image
            if garbled(text) and garble_share(text) > 0.15:
                garbled_pages.extend((code, ry, s_, p) for s_ in secs)
                prev = None
                continue
            if prev is None or p != prev + 1 or cur == "ignore":
                cur = next(s_ for s_ in PRIORITY if s_ in secs)
            ls = lines_of(text)
            for idx, line in enumerate(ls):
                flat = re.sub(r"\s+", "", line + (ls[idx + 1] if idx + 1 < len(ls) else ""))
                h = heading_of(re.sub(r"\s+", "", line)) or (heading_of(flat) if len(line) < 30 else None)
                if h:
                    cur = h
                tagged.append((line, cur, p))
            prev = p
        # dictionary pass: full names of TW listed companies, matched across a line break
        # ('統一超商' + '股份有限公司' in an org-chart box) - catches names the line parser splits
        for idx, (t, s_, p_) in enumerate(tagged):
            if s_ != "affiliates":
                continue
            window = re.sub(r"\s+", "", t + (tagged[idx + 1][0] if idx + 1 < len(tagged) else ""))
            for m in listed_rx().finditer(window):
                if m.start() < len(re.sub(r"\s+", "", t)):
                    rows.append(dict(reporter=code, report_year=ry, section=s_, affiliate_raw=m.group(0), page=p_,
                                     snippet=window[max(0, m.start() - 20):m.end() + 30][:80], extracted_by="rule_dict",
                                     relation_desc=REL[s_], direction=DIRN[s_], pct_direct=""))
        for name, nums, sec in entities_with_numbers([(t, (s_, p_)) for t, s_, p_ in tagged]):
            sec, p = sec      # tag = (section, page)
            if sec == "ignore":
                continue
            v = pcts(nums)
            row = dict(reporter=code, report_year=ry, section=sec, affiliate_raw=name, page=p,
                       snippet=re.sub(r"\s+", " ", name + " " + " ".join(nums[:7]))[:80], extracted_by="rule")
            if sec == "shareholders":
                if not v:          # a name in the 前十名 table always has a %; no % = text outside the table
                    continue
                row.update(relation_desc=REL[sec], direction=DIRN[sec], pct_direct=v[0])
            elif sec == "crossholding":
                if not v:
                    continue
                # the first group (本公司投資: shares, %) is blank ('- -' or '0 0') when the first % sits after >= 2 tokens
                fi = first_pct_index(nums)
                row.update(relation_desc=REL[sec], direction=DIRN[sec], pct_direct=(v[0] if fi is not None and fi <= 1 else ""),
                           pct_combined=v[-1])
            else:
                row.update(relation_desc=REL[sec], direction=DIRN[sec], pct_direct="")
            rows.append(row)
    return rows, garbled_pages


def llm_rows():
    rows = []
    for f in sorted((RAW / "llm" / "aff").glob("*.tsv")):
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                if not r.get("affiliate_raw"):
                    continue
                r["extracted_by"] = EXTRACTED_BY
                r["llm_file"] = f.name
                rows.append(r)
    return rows


def main():
    rules, gpages = rule_rows()
    llm = llm_rows()
    # LLM rows replace rule rows for the same (reporter, year, section, page) - the LLM read those pages
    # (from the page image when the text layer is garbled)
    llm_keys = {(r["reporter"], r["report_year"], r["section"], str(r["page"])) for r in llm}
    rows = llm + [r for r in rules if (r["reporter"], r["report_year"], r["section"], str(r["page"])) not in llm_keys]
    # on duplicates keep the LLM row, then the table-parser row (has %), then the dictionary hit
    order = {EXTRACTED_BY: 0, "rule": 1, "rule_dict": 2}
    rows.sort(key=lambda r: order.get(r["extracted_by"], 3))
    # de-duplicate per (reporter, year, section, normalised name)
    seen, out = set(), []
    rep = reports()
    for r in rows:
        if r["section"] == "affiliates" and r.get("direction") in ("", None):
            r["direction"] = "unclear"
        k = (r["reporter"], r["report_year"], r["section"], norm(r["affiliate_raw"]))
        if k in seen or norm(r["affiliate_raw"]) == "":
            continue
        seen.add(k)
        nid, how = resolve(r["affiliate_raw"])
        if nid == r["reporter"]:
            continue            # the reporter itself (org-chart root, its own row in the tables)
        meta = rep[(r["reporter"], r["report_year"])]
        out.append(dict(reporter=r["reporter"], affiliate_raw=r["affiliate_raw"], affiliate_id=nid,
                        關係描述=r.get("relation_desc", ""), 持股比例=r.get("pct_direct", ""),
                        綜合持股比例=r.get("pct_combined", ""), direction=r.get("direction", ""),
                        section=r["section"], report_year=r["report_year"], valid_from=meta["announce_date"],
                        page=r["page"], snippet=r.get("snippet", ""), resolve_method=how,
                        source_ref=meta["url"], extracted_by=r["extracted_by"], verified="none"))
    out.sort(key=lambda r: (r["reporter"], r["report_year"], r["section"], r["affiliate_raw"]))
    vs = OUTDIR / "verify_sample.csv"
    if vs.exists():
        spot = {tuple(r["task_id"].split(":", 4)[1:]) for r in read_csv(vs) if r["task_id"].startswith("A:")}
        for r in out:
            if (r["reporter"], r["report_year"], r["section"], r["affiliate_raw"]) in spot:
                r["verified"] = "spot"
    fields = ["reporter", "affiliate_raw", "affiliate_id", "關係描述", "持股比例", "綜合持股比例", "direction", "section",
              "report_year", "valid_from", "page", "snippet", "resolve_method", "source_ref", "extracted_by", "verified"]
    write_csv(OUTDIR / "affiliates.csv", out, fields)
    write_csv(RAW / "aff_garbled_pages.csv",
              [dict(code=c, report_year=y, section=s, page=p) for c, y, s, p in gpages], ["code", "report_year", "section", "page"])
    import collections
    print("rows", len(out), "resolved", sum(1 for r in out if r["affiliate_id"]))
    print(collections.Counter((r["report_year"], r["section"]) for r in out))
    print("garbled pages left to LLM:", len(gpages), "reports:", len({(c, y) for c, y, s, p in gpages}),
          "covered by LLM:", len({(c, y, s, str(p)) for c, y, s, p in gpages} & llm_keys))


if __name__ == "__main__":
    main()
