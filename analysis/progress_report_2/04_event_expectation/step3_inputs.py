"""04 步驟 3：切出「股票 × 交易日」單位，組兩組輸入（不遮名 named／遮名 masked）。不呼叫 AI。

輸出：data/derived/progress_report_2/04/units.parquet（每列一個單位，含兩組輸入全文與雜湊）
      outputs/units_summary.csv
"""
import glob
import hashlib
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PACK = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117"
DER = ROOT / "data/derived/progress_report_2/04"
STATIC = PACK / "esun-agent-fund/ai_branch/cache/static"
DEV = ("2026-09-01", "2026-10-23")
TEST = ("2026-10-26", "2026-11-16")
MEMORY_DAYS = 30
CAP_CHARS = 17000  # 每筆輸入上限 ≈ 2 萬 token（試呼叫實測 1 字 ≈ 1.17 token）；11/17 使用者選 A
SRC_NAME = {"twse_material": "重大訊息", "tpex_material": "重大訊息", "twse_attention": "注意股公告",
            "tpex_attention": "注意股公告", "twse_disposal": "處置股公告", "tpex_disposal": "處置股公告", "cnyes": "鉅亨網新聞"}


def trading_days():
    P = pd.read_pickle(ROOT / "data/tej/panel.pkl")
    tej = [d.strftime("%Y-%m-%d") for d in P["close"].index if d >= pd.Timestamp("2026-07-01")]
    raw = sorted(os.path.basename(f)[:10] for f in glob.glob(str(PACK / "repo_資料探勘/remediation_v1/data_live/raw/twse_quotes/*.raw")))
    return sorted(set(tej) | set(raw))


def companies():
    out = {}
    for r in json.load(open(STATIC / "twse_company.json", encoding="utf-8")):
        out[r["公司代號"]] = dict(short=r["公司簡稱"], full=r["公司名稱"], people=[r.get("董事長", ""), r.get("總經理", "")],
                                 en=r.get("英文簡稱", ""))
    for r in json.load(open(STATIC / "tpex_company.json", encoding="utf-8")):
        out[r["SecuritiesCompanyCode"]] = dict(short=r["CompanyAbbreviation"], full=r["CompanyName"],
                                               people=[r.get("Chairman", ""), r.get("GeneralManager", "")])
    return out


# ---------- 遮名 ----------
SUB = re.compile(r"(?:子公司|孫公司)[\s:：]*([^\s，,。、；;()（）「」]{2,30}?(?:股份有限公司|有限公司|\(股\)公司|（股）公司|公司|Inc\.?|Ltd\.?|Corp\.?|Co\.,? ?Ltd\.?))")
EN_SFX = r"(?:Inc\.?|Ltd\.?|Limited|Corp(?:oration)?\.?|Co\.,? ?Ltd\.?|LLC|L\.L\.C\.|S\.A\.U\.|S\.A\.|S\.R\.L\.|GmbH|B\.V\.|N\.V\.|Pte\.? ?Ltd\.?|Pty\.? ?Ltd\.?|AG|PLC|Sdn\.? ?Bhd\.?|K\.K\.|SAS)"
SUB_EN = re.compile(r"(?:子公司|孫公司)[\s:：]*([A-Z][A-Za-z0-9&.,'\- ]{1,80}?(?:\([A-Za-z .]+\)\s*)?" + EN_SFX + r")")
EN_STOP = {"Taiwan", "Global", "International", "Asia", "Pacific", "Holding", "Holdings", "Investment", "Investments", "Technology",
           "Technologies", "China", "Japan", "Korea", "America", "American", "Europe", "World", "General", "United", "Advanced", "First", "New"}


def name_terms(code, info, texts):
    terms = {code}
    if info:
        terms |= {info["short"], info["full"], info["full"].replace("股份有限公司", ""), info["full"].replace("股份有限公司", "(股)公司")}
        terms |= {p.strip() for p in info["people"] if len(p.strip()) >= 2 and p.strip() not in "－-"}
        if info["full"].startswith("臺灣"):
            terms.add("台灣" + info["full"][2:])
    subs, en = set(), set()
    for t in texts:
        subs |= {m.group(1) for m in SUB.finditer(t)}
        for m in SUB_EN.finditer(t):
            subs.add(m.group(1).strip())
            w = m.group(1).split()[0].strip(",.")
            if len(w) >= 4 and w not in EN_STOP:
                en.add(w)  # 英文子公司名的品牌字（例：Evergreen）
    if info and len(info.get("en", "")) >= 3:
        en.add(info["en"])
    terms = sorted({t for t in terms if t and len(t) >= 2}, key=len, reverse=True)
    return terms, sorted(subs, key=len, reverse=True), sorted(en, key=len, reverse=True)


def mask_names(text, terms, subs, people, en=()):
    for s in subs:
        text = text.replace(s, "子公司甲")
    for w in en:
        text = re.sub(rf"(?<![A-Za-z]){re.escape(w)}(?![a-z])", "公司A", text)
    for t in terms:
        if t in people:
            text = text.replace(t, "某經理人")
        elif re.fullmatch(r"\d{4,6}", t):
            text = re.sub(rf"(?<!\d){t}(?!\d)", "公司A代號", text)
        else:
            text = text.replace(t, "公司A")
    return text


DATE_PATS = [  # (regex, 轉成 date 的函式)
    (r"(20\d{2})[ \t]*[-/.年][ \t]*(\d{1,2})[ \t]*[-/.月][ \t]*(\d{1,2})(?:[ \t]*日)?", lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (r"(?:民國)?[ \t]*(1[01]\d)[ \t]*[-/.年][ \t]*(\d{1,2})[ \t]*[-/.月][ \t]*(\d{1,2})(?:[ \t]*日)?", lambda m: (int(m[1]) + 1911, int(m[2]), int(m[3]))),
    (r"(?<!\d)(1[01]\d)(\d{2})(\d{2})(?!\d)", lambda m: (int(m[1]) + 1911, int(m[2]), int(m[3]))),
    (r"(?<![\d年])(\d{1,2})[ \t]*月[ \t]*(\d{1,2})[ \t]*日", None),  # 只有月日：用 T 的年份
    (r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])", None),
]


def mask_dates(text, T):
    t0 = date.fromisoformat(T)

    def rel(y, mo, d):
        try:
            k = (date(y, mo, d) - t0).days
        except ValueError:
            return None
        return f"D{k:+d}" if k else "D+0"

    for pat, fn in DATE_PATS:
        def rep(m, fn=fn):
            if fn:
                r = rel(*fn(m))
            else:
                mo, d = int(m[1]), int(m[2])
                y = t0.year if (mo, d) <= (t0.month, t0.day) or mo <= t0.month + 1 else t0.year - 1
                r = rel(y, mo, d) if 1 <= mo <= 12 else None
            return r or m[0]
        text = re.sub(pat, rep, text)
    text = re.sub(r"今\s*[（(]\s*\d{1,2}\s*[)）]\s*日", "今日", text)
    text = re.sub(r"(?:民國)?[ \t]*1[01]\d\s*年", lambda m: f"Y{int(re.sub(r'[^0-9]', '', m[0])) + 1911 - t0.year:+d}年", text)
    text = re.sub(r"20[12]\d\s*年", lambda m: f"Y{int(m[0][:4]) - t0.year:+d}年", text)
    return text


# ---------- 輸入 ----------
def render(code, T, mem, new_ids, info, masked, terms=None, subs=None, people=(), en=(), brief=frozenset()):
    head_co = "公司A" if masked else f"{info['short'] if info else ''}（{code}）"
    head_t = "D+0 08:30" if masked else f"{T} 08:30"
    lines = [f"預測時點：{head_t}", f"公司：{head_co}", f"事件（共 {len(mem)} 則，依時間排序；★ 表示上一個預測時點之後的新事件）："]
    for i, r in enumerate(mem.itertuples(), 1):
        pub = datetime.fromisoformat(r.published_at)
        when = pub.strftime("%Y-%m-%d") + ("" if r.precision == "date" else pub.strftime(" %H:%M"))
        body = f"{r.title}\n{r.text}" if not r.text.startswith(r.title[:10]) else r.text
        if r.event_id in brief:
            body = f"{r.title}（僅列標題）"
        if masked:
            k = (pub.date() - date.fromisoformat(T)).days
            when = f"D{k:+d}" + ("" if r.precision == "date" else pub.strftime(" %H:%M"))
            body = mask_dates(mask_names(body, terms, subs, people, en), T)
        star = "★" if r.event_id in new_ids else ""
        lines.append(f"\n[{i}]{star} {when}｜{SRC_NAME[r.source]}\n{body}")
    return "\n".join(lines)


# ---------- 遮名 v2（11/18 洩漏檢查 40/50 失敗後追加；疊在 v1 遮名結果上，不動 units.parquet）----------
AMOUNT = re.compile(r"(?<![A-Za-z\dD])[+\-]?\d[\d,]*(?:\.\d+)?\s*(?:兆|億|萬|仟|千|百萬)?\s*(?:新台幣|台幣|美元)?\s*(?:元|張|股|億|萬|兆)")
FIELD = re.compile(r"((?:姓名|簡歷|級職|經歷|學歷)[^:：\n]{0,24}[:：])(.*?)(?=\n\s*\d{1,2}[.．]|\Z)", re.S)


COMMON = set("新興 世界 中華 互動 傳奇 光明 信義 聯合 農林 漢唐 美食 大眾 大綜 大量 達能 佳能 能率 統一 精華 正文 全球 國際 永續 綜合 科技 投資 營建 生技".split())


def v2_lexicon():
    """全部上市櫃公司的簡稱、全名、金控／控股字根、董事長與總經理、英文簡稱 → 一個正規式。"""
    names, people, en = set(), set(), set()
    for c, i in companies().items():
        names |= {i["short"], i["full"], i["full"].replace("股份有限公司", "")}
        s = i["short"].replace("-KY", "").replace("*", "")
        names.add(s)
        if s[-1:] in "金控" and len(s) >= 3:
            names.add(s[:-1])  # 華南金 → 華南（華南永昌、華南銀行）
        people |= {p.strip() for p in i["people"] if len(p.strip()) >= 3 and (not p.strip().isascii() or " " in p.strip())}
        if len(i.get("en", "")) >= 3:
            en.add(i["en"])
    names -= COMMON  # 簡稱剛好是常用詞的不遮（審查 11/18）
    alt = lambda xs: "|".join(re.escape(x) for x in sorted({x for x in xs if len(x) >= 2}, key=len, reverse=True))
    return re.compile(alt(names)), re.compile(alt(people)), re.compile(rf"(?<![A-Za-z])(?:{alt(en)})(?![a-z])")


def mask_v2(text, lex, industries):
    names, people, en = lex
    text = FIELD.sub(lambda m: m[1] + "〔遮〕", text)  # 重訊的人名、簡歷欄整欄遮掉
    text = people.sub("某經理人", text)
    text = names.sub("某公司", text)
    text = en.sub("某公司", text)
    for ind in industries:
        text = text.replace(ind, "某產業")
    text = re.sub(r"(主要業務為|主要經營|主要產品為).*?(?=註：|\n|$)", r"\1〔遮〕", text)  # 鉅亨營收速報的公司業務描述
    text = re.sub(r"(?<![\d.,])\d{4}(?:-TW|\.TW)?(?=\s*[)）】]?\s*某公司|-TW|\.TW)", "某代號", text)  # 其他公司的代號
    text = re.sub(r"(某公司\s*[(（【]?\s*)\d{4}(?!\d)", r"\1某代號", text)
    text = AMOUNT.sub(lambda m: m[0].lstrip()[:1].strip("0123456789") + "X" + re.sub(r"[\d,.\s+\-]", "", m[0]), text)  # 金額、股價、張數只留正負號與單位（買超／賣超方向保留）
    return text


def main_v2():
    import step4_call as S4
    U = pd.read_parquet(DER / "units.parquet")
    lex = v2_lexicon()
    inds = sorted({v for v in S4.IND_NAME.values() if v not in ("其他", "綜合")}, key=len, reverse=True)
    out = U[["T", "code", "set"]].copy()
    out["input_masked"] = [mask_v2(t, lex, inds) for t in U.input_masked]
    out["sha_masked"] = [hashlib.sha256(t.encode()).hexdigest() for t in out.input_masked]
    out.to_parquet(DER / "units_masked_v2.parquet", index=False)
    print(f"units_masked_v2.parquet：{len(out)} 筆；平均字數 v1 {U.input_masked.str.len().mean():.0f} → v2 {out.input_masked.str.len().mean():.0f}")


def main():
    if sys.argv[1:] == ["masked_v2"]:
        return main_v2()
    E = pd.read_parquet(DER / "events.parquet")
    days = trading_days()
    co = companies()
    units = []
    for T in [d for d in days if DEV[0] <= d <= TEST[1]]:
        prev = days[days.index(T) - 1]
        cut, lo_new = f"{T}T08:30:00+08:00", f"{prev}T08:30:00+08:00"
        lo_mem = (datetime.fromisoformat(cut) - timedelta(days=MEMORY_DAYS)).isoformat()
        new = E[(E.published_at > lo_new) & (E.published_at <= cut)]
        for code in sorted(new.code.unique()):
            mem = E[(E.code == code) & (E.published_at >= lo_mem) & (E.published_at <= cut)]
            info = co.get(code)
            terms, subs, en = name_terms(code, info, mem.text.tolist())
            people = {p.strip() for p in (info or {}).get("people", [])}
            nid = set(new[new.code == code].event_id)
            brief = set()  # 超過上限：從最舊的非★事件開始只留標題（以不遮名輸入判斷，兩組同一套）
            a = render(code, T, mem, nid, info, False)
            n_full = len(a)
            for eid in [e for e in mem.event_id if e not in nid]:
                if len(a) <= CAP_CHARS:
                    break
                brief.add(eid)
                a = render(code, T, mem, nid, info, False, brief=brief)
            b = render(code, T, mem, nid, info, True, terms, subs, people, en, brief=brief)
            units.append(dict(T=T, code=code, set="dev" if T <= DEV[1] else "test", n_mem=len(mem), n_new=len(nid),
                              input_named=a, input_masked=b, chars=len(a), chars_full=n_full, n_brief=len(brief),
                              sha_named=hashlib.sha256(a.encode()).hexdigest(), sha_masked=hashlib.sha256(b.encode()).hexdigest()))
    U = pd.DataFrame(units)
    U.to_parquet(DER / "units.parquet", index=False)
    S = U.groupby("set").agg(units=("code", "size"), days=("T", "nunique"), stocks=("code", "nunique"),
                             mem_mean=("n_mem", "mean"), mem_median=("n_mem", "median"), mem_max=("n_mem", "max"),
                             mem_ge5=("n_mem", lambda s: int((s >= 5).sum())), chars_mean=("chars", "mean"), chars_max=("chars", "max"),
                             chars_full_mean=("chars_full", "mean"), capped=("n_brief", lambda s: int((s > 0).sum())))
    S.to_csv(HERE / "outputs/units_summary.csv", encoding="utf-8-sig")
    print(S.round(1).to_string())


if __name__ == "__main__":
    main()
