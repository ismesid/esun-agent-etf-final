"""Locate the sections this layer reads, by keyword (never by appendix number), and write text packets
for the LLM extraction step.

Sections
  s18 : 「最近二年度任一年度中曾占進（銷）貨總額百分之十以上之客戶／供應商」 (body of the report)
  aff : 主要股東（前十名）, 綜合持股比例, 關係企業組織圖／各關係企業基本資料
  ct  : 重要契約 (營運概況; 契約性質 | 當事人 | 契約起訖日期 | 主要內容 | 限制條款)
  rp  : 財報附表「與關係人進、銷貨之金額達新臺幣一億元或實收資本額百分之二十以上」(格式五之七)
        and「母子公司間業務關係及重要交易往來情形」(格式五之九)

Output: raw/annual_report_rel/locate.csv  (code, report_year, section, pages)
        raw/annual_report_rel/packets/<section>/FY<year>_<code>.txt  (page texts with ===== PAGE n ===== markers)
        with --keep: existing packets are left untouched, only missing ones are written (listed in new_packets.csv)
Run: python -u annual_report_10_locate.py [--keep]
"""
import re
import sys
from annual_report_common import RAW, ROOT, pages, reports, write_csv

TOC = re.compile(r"(\.{6,}|…{3,}|‧{6,}|·{6,}|目\s*錄)")
P10 = re.compile(r"(百\s*分\s*之\s*十|10\s*[%％])\s*以\s*上")
CS = re.compile(r"(客\s*戶|供\s*應\s*商|進\s*貨|銷\s*貨|廠\s*商)")
S18_TITLE = re.compile(
    r"(最近(二|兩|2)\s*年度?.{0,40}?(進|銷)|主要\s*(進|銷)\s*[\(（]?\s*(銷|進)?\s*[\)）]?\s*貨\s*(客戶|廠商|對象)"
    r"|(進|銷)貨.{0,12}(百分之十|10\s*[%％])\s*以上|(百分之十|10\s*[%％])\s*以上.{0,12}(客戶|供應商))", re.S)
FS_START = re.compile(r"(會計師查核報告|會計師查核報告書|INDEPENDENT AUDITORS)")
FS_NOTE = re.compile(r"(部門資訊|營運部門|主要客戶資訊|財務報告附註|附註\s*[\(（]續)")

AFF_KEYS = {
    "shareholders": re.compile(r"(主要股東名單|前\s*十\s*名\s*之?\s*股東|主要股東名稱)"),
    "crossholding": re.compile(r"(綜合持股(比例|情形)|合併計算綜合持股)"),
    "affiliates": re.compile(r"(關係企業組織圖|各?關係企業基本資料)"),
}
AFF_END = re.compile(r"(各關係企業董事|各關係企業營運概況|整體關係企業經營業務|推定為有控制與從屬)")

RP_KEYS = {
    "rp_trade": re.compile(r"與\s*關\s*係\s*人\s*進\s*[、,，]?\s*銷\s*貨.{0,30}(一億元|百分之二十|20\s*[%％])", re.S),
    "rp_group": re.compile(r"母子公司間.{0,20}業務關係.{0,10}重要交易往來", re.S),
}
RP_NEXT = re.compile(r"(應收關係人款項|從事衍生(性)?工具交易|被投資公司名稱、所在地區|轉投資大陸|大陸投資資訊|主要股東資訊)")

CAP = {"ct": 4, "s18": 3, "shareholders": 4, "crossholding": 4, "affiliates": 10, "rp_trade": 8, "rp_group": 8}


def squash(t):
    t = re.sub(r"[ \t　]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t)


def fs_start(pg):
    """first page of the auditor's report (heading near the top and an opinion paragraph)"""
    for i, t in enumerate(pg):
        f = re.sub(r"\s+", "", t)
        if i > 20 and FS_START.search(f[:250]) and re.search(r"(查核意見|意見|Opinion)", f):
            return i
    return len(pg)


S18_T1 = re.compile(r"最近(二|兩|2)年度?.{0,40}?(進|銷|營業收入|營收)")
S18_T2 = re.compile(r"(主要進[\(]?銷[\)]?貨|主要進貨|主要銷貨|主要供應商|主要客戶|進銷貨客戶|進貨廠商|銷貨客戶)")


def find_s18(pg, fs):
    best, best_score = None, 0
    for i, t in enumerate(pg):
        if is_toc(i, t):
            continue
        tt = re.sub(r"\s+", "", t)
        if not (S18_T1.search(tt) or S18_T2.search(tt) or P10.search(t)):
            continue
        if not re.search(r"(進貨|銷貨|營業收入|營收)", tt):
            continue
        score = 0
        if S18_T1.search(tt):
            score += 3
        if S18_T2.search(tt):
            score += 2
        if P10.search(t):
            score += 2
        if re.search(r"(進貨淨額|銷貨淨額|營業收入淨額|營收淨額|銷售淨額)", tt):
            score += 2
        if re.search(r"金額", tt) and re.search(r"(比率|占|佔)", tt):
            score += 1
        if FS_NOTE.search(tt) or re.search(r"(重要客戶資訊|附註)", tt):
            score -= 4
        if i >= fs:
            score -= 2
        if score > best_score:
            best, best_score = i, score
    if best is None or best_score < 5:
        return []
    out = [best]
    if best + 1 < len(pg):
        out.append(best + 1)
    if best > 0:
        out.insert(0, best - 1)
    return out[: CAP["s18"]]


def is_toc(i, t):
    if i < 15 and re.search(r"目\s*錄|CONTENTS?", t):
        return True
    return len(re.findall(r"\.{6,}|…{3,}|‧{6,}|·{6,}|-{8,}", t)) > 3


def real_heading(flat_text, rx):
    """at least one match that is a heading, not a cross-reference (「請參閱…之關係企業組織圖（第97頁）」)"""
    for m in rx.finditer(flat_text):
        before, after = flat_text[max(0, m.start() - 40):m.start()], flat_text[m.end():m.end() + 6]
        if re.search(r"(請參閱|請參照|請詳|參見|詳見|參閱)", before) or re.match(r"[\(（]?第\d", after):
            continue
        return True
    return False


def has_numbers(flat_text):
    """a real table page has several percentages or comma-grouped share counts (a TOC page has none)"""
    return len(re.findall(r"\d+(?:\.\d+)?[%％]", flat_text)) >= 2 or len(re.findall(r"\d{1,3}(?:,\d{3}){2,}", flat_text)) >= 3


XH_END = re.compile(r"(募資情形|股本來源|資本及股份|公司債辦理情形)")


def find_aff(pg, fs):
    res = {}
    flat = [re.sub(r"\s+", "", t) for t in pg]
    body = range(len(pg))  # 特別記載事項 (affiliates) usually comes after the financial statements
    for key, rx in AFF_KEYS.items():
        hits = [i for i in body if rx.search(flat[i]) and not is_toc(i, pg[i])]
        if key == "affiliates":
            hits = [i for i in hits if real_heading(flat[i], rx)]
        if not hits:
            continue
        if key == "affiliates":
            # from the first heading hit, run forward until the next sub-section heading (cap)
            start = hits[0]
            sel = []
            for i in range(start, min(start + CAP[key], len(pg))):
                sel.append(i)
                if i > start and AFF_END.search(flat[i]):
                    break
            res[key] = sel
        elif key == "crossholding":
            good = [i for i in hits if has_numbers(flat[i][rx.search(flat[i]).start():])] or hits
            start = good[0]
            sel = [start]
            for i in range(start + 1, min(start + CAP[key], len(pg))):
                if XH_END.search(flat[i][:200]):
                    break
                sel.append(i)
                if XH_END.search(flat[i]):
                    break
            res[key] = sel
        else:
            # shareholders: body of the report, or the financial-statement schedule 主要股東資訊
            # (pages of the directors section - 法人股東之主要股東 - are not the reporter's shareholder list)
            hits = [i for i in hits if has_numbers(flat[i]) and (i < fs or "主要股東資訊" in flat[i])
                    and not (re.search(r"(法人股東之主要股東|法人之主要股東|法人股東名稱|主要股東為法人)", flat[i])
                             and not re.search(r"(前十名之?股東.{0,6}(相互|關係)|主要股東名單)", flat[i]))]
            if hits:
                res[key] = sorted(set(hits))[: CAP[key]]
    return res


def find_rp(pg, fs):
    res = {}
    for key, rx in RP_KEYS.items():
        hits = [i for i in range(fs, len(pg)) if rx.search(re.sub(r"\s+", "", pg[i])[:600])]
        if not hits:
            continue
        sel = []
        for i in range(hits[0], min(hits[0] + CAP[key], len(pg))):
            if i > hits[0] and RP_NEXT.search(re.sub(r"\s+", "", pg[i])[:400]) and not rx.search(re.sub(r"\s+", "", pg[i])[:600]):
                break
            sel.append(i)
        res[key] = sel
    return res


# glyphs that only show up when a font's ToUnicode map is broken (Cyrillic..Khmer, radicals, Ext-A, Yi, Hangul, PUA...)
GARBLE = re.compile("[Ͱ-῿⺀-⿿㐀-䶿ꀀ-꓏ꥠ-꧟가-힯-㇀-㇯]")
HAN = re.compile("[一-鿿]")


def garbled(t):
    w, h = len(GARBLE.findall(t)), len(HAN.findall(t))
    return w > 30 and w / (h + w) > 0.02


def render_png(code, ry, page_no, section):
    import fitz
    fitz.TOOLS.mupdf_display_errors(False)
    d = RAW / "png" / section
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"FY{ry}_{code}_p{page_no}.png"
    if not out.exists():
        doc = fitz.open(ROOT / reports()[(code, ry)]["local_path"])
        doc[page_no - 1].get_pixmap(matrix=fitz.Matrix(2, 2)).save(str(out))
    return out


CT_BUDGET = 7000                     # max characters of a contracts packet
TRIM = {"s18": (1500, None, 6000)}   # chars kept from (page before, best page, page after); None = all


CT_KEY = re.compile(r"重要契約")
CT_TABLE = re.compile(r"(當事人|契約起[訖迄]|起[訖迄]日期|主要內容|限制條款)")
CT_END = re.compile(r"(財務概況|最近五年度簡明|簡明資產負債表|簡明綜合損益表|最近五年度財務分析)")


def find_ct(pg, fs):
    """重要契約 table (營運概況): first non-TOC page with the heading and table words, plus continuation pages"""
    flat = [re.sub(r"\s+", "", t) for t in pg]
    for i in range(min(fs, len(pg))):
        if is_toc(i, pg[i]) or not CT_KEY.search(flat[i]):
            continue
        m = CT_KEY.search(flat[i])
        if not (CT_TABLE.search(flat[i][m.start():]) or (i + 1 < len(pg) and CT_TABLE.search(flat[i + 1][:400]))):
            continue
        if not real_heading(flat[i], CT_KEY):
            continue
        sel = [i]
        for j in range(i + 1, min(i + CAP["ct"], len(pg))):
            if CT_END.search(flat[j][:300]):
                break
            sel.append(j)
            if CT_END.search(flat[j]):
                break
        return sel
    return []


KEEP = "--keep" in sys.argv      # do not rewrite packets that already exist (their extraction rows are on disk)
NEW_PACKETS = []


def write_packet(section, code, ry, pg, idx, title_hint):
    d = RAW / "packets" / section
    d.mkdir(parents=True, exist_ok=True)
    if KEEP and (d / f"FY{ry}_{code}.txt").exists():
        return
    NEW_PACKETS.append((section, f"FY{ry}_{code}"))
    rep = reports()[(code, ry)]
    written = 0
    with open(d / f"FY{ry}_{code}.txt", "w", encoding="utf-8") as f:
        f.write(f"# reporter={code} report_year={ry} announce_date={rep['announce_date']} file={rep['local_path']} section={section} ({title_hint})\n")
        for i in idx:
            f.write(f"\n===== PAGE {i + 1} =====\n")
            if garbled(pg[i]):
                png = render_png(code, ry, i + 1, section)
                f.write(f"[TEXT GARBLED (broken font map) - read the page image instead: {png}]\n")
            text = squash(pg[i])
            if section == "ct":
                # keep the contracts table only: from the heading on the first page, up to the next chapter
                if i == idx[0]:
                    m = re.search(r"重\s*要\s*契\s*約", text)
                    text = text[m.start():] if m else text
                m = CT_END.search(text)
                if m and i != idx[0]:
                    text = text[:m.start()]
                budget = CT_BUDGET - written
                if budget <= 0:
                    f.write("[... truncated ...]" + chr(10))
                    break
                text = text[:budget]
                written += len(text)
            if section in TRIM and len(idx) == 3:
                keep = TRIM[section][idx.index(i)]
                if keep is not None:
                    text = text[-keep:] if i == idx[0] else text[:keep]
            f.write(text)


def main():
    rows = []
    for (code, ry) in sorted(reports()):
        pg = pages(code, ry)
        fs = fs_start(pg)
        s18 = find_s18(pg, fs)
        if s18:
            write_packet("s18", code, ry, pg, s18, "10% customer/supplier table")
        rows.append(dict(code=code, report_year=ry, section="s18", pages=";".join(str(i + 1) for i in s18), fs_start=fs + 1))
        aff = find_aff(pg, fs)
        aff_pages = sorted(set(i for v in aff.values() for i in v))
        if aff_pages:
            write_packet("aff", code, ry, pg, aff_pages, ",".join(sorted(aff)))
        for k in AFF_KEYS:
            rows.append(dict(code=code, report_year=ry, section=k, pages=";".join(str(i + 1) for i in aff.get(k, [])), fs_start=fs + 1))
        ct = find_ct(pg, fs)
        if ct:
            write_packet("ct", code, ry, pg, ct, "important contracts")
        rows.append(dict(code=code, report_year=ry, section="ct", pages=";".join(str(i + 1) for i in ct), fs_start=fs + 1))
        rp = find_rp(pg, fs)
        rp_pages = sorted(set(i for v in rp.values() for i in v))
        if rp_pages:
            write_packet("rp", code, ry, pg, rp_pages, ",".join(sorted(rp)))
        for k in RP_KEYS:
            rows.append(dict(code=code, report_year=ry, section=k, pages=";".join(str(i + 1) for i in rp.get(k, [])), fs_start=fs + 1))
    write_csv(RAW / "locate.csv", rows, ["code", "report_year", "section", "pages", "fs_start"])
    import collections
    c = collections.Counter((r["report_year"], r["section"]) for r in rows if r["pages"])
    for k in sorted(c):
        print(k, c[k])
    print("packets written:", dict(collections.Counter(sec for sec, _ in NEW_PACKETS)))
    if KEEP:
        write_csv(RAW / "new_packets.csv", [dict(section=a, packet=b) for a, b in NEW_PACKETS], ["section", "packet"])


if __name__ == "__main__":
    sys.exit(main())
