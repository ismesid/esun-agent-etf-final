r"""
真實經理人的行為參數（00981A 每日持股，統一投信官網 PCF）→ manager_behavior.md、daily.csv
量：持股檔數、集中度（前 1/5/10 大、HHI）、台積電權重、股票與期貨曝險、換手（每單位持股股數變化 × 價格 ÷ 每單位淨值，排除申購買回造成的規模變動）、
    新增／出清檔數、持有天數、權重落在官方 150 檔的比例、產業分布。
只讀原始 JSON 與 ai_branch 的產業對照；不連網。
"""
from __future__ import annotations
import glob, json, os, re, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
import common as C  # noqa: E402

ETF = sys.argv[1] if len(sys.argv) > 1 else "00981A"
RAW = os.path.join(HERE, "raw", ETF)


def ms(s):
    return pd.Timestamp(int(re.search(r"\d+", s).group()), unit="ms", tz="UTC").tz_convert("Asia/Taipei").tz_localize(None).normalize()


def load_nomura():
    """野村 GetFundTradeInfo：Entries.CNavDt（持股日）、CAnceTotalAv（淨資產）、CAnceTotalIssues（單位數）、Stocks、其他部位清單"""
    days = {}
    for p in sorted(glob.glob(os.path.join(RAW, "*.json"))):
        e = (json.load(open(p, encoding="utf-8")) or {}).get("Entries") or {}
        st = [(str(s["CStockCode"]).strip(), s["CStockName"].strip(), float(s["CQuantity"]), float(s["CWeightsPct"]) / 100)
              for s in e.get("Stocks") or [] if s.get("CQuantity")]
        if not st or not e.get("CAnceTotalAv") or not e.get("CNavDt"):
            continue
        fut = 0.0
        for k, v in e.items():                                   # 期貨等其他部位（欄位名稱不確定，含 Weights 的清單都算）
            if k != "Stocks" and isinstance(v, list):
                for x in v:
                    w = next((x[c] for c in x if "Weight" in c and isinstance(x[c], (int, float))), None)
                    if w is not None:
                        fut += float(w) / 100
        t = pd.Timestamp(e["CNavDt"][:10])
        days[t] = dict(nav=float(e["CAnceTotalAv"]), units=float(e["CAnceTotalIssues"]), stocks=st, fut=fut)
    return dict(sorted(days.items()))


def load():
    if ETF == "00980A":
        return load_nomura()
    days = {}
    for p in sorted(glob.glob(os.path.join(RAW, "*.json"))):
        j = json.load(open(p, encoding="utf-8"))
        pcf = {x["PCFCode"]: x["Amount"] for x in j.get("pcf", [])}
        if not pcf or not pcf.get("NAV"):
            continue
        st, fut = [], 0.0
        tran = None
        for a in j.get("asset", []):
            for d in a.get("Details") or []:
                tran = tran or ms(d["TranDate"])
                if a["AssetCode"] == "ST":
                    st.append((str(d["DetailCode"]).strip(), d["DetailName"].strip(), float(d["Share"]), float(d["NavRate"]) / 100))
                elif a["AssetCode"] == "GD":
                    fut += (1 if d.get("Position") == "B" else -1) * float(d["NavRate"]) / 100
        if tran is None or not st or tran < pd.Timestamp("2025-05-01"):      # 少數檔的明細日期欄位壞掉（1970）→ 改用查詢日的前一個工作日
            if not st:
                continue
            q = pd.Timestamp(os.path.basename(p)[:10])
            tran = (q - pd.offsets.BDay(1)).normalize()
            if tran in days:
                continue
        days[tran] = dict(nav=pcf["NAV"], units=pcf.get("OUT_UNIT"), stocks=st, fut=fut)
    return dict(sorted(days.items()))


def main():
    D = load()
    off = set(C.codes150())
    ind = C.universe().set_index("code").industry.to_dict()
    # 產業：官方 150 以外的代號用證交所／櫃買公司基本資料
    for f, kc, ki in (("twse_company.json", "公司代號", "產業別"), ("tpex_company.json", "SecuritiesCompanyCode", "SecuritiesIndustryCode")):
        for r in C.jload(os.path.join(C.CACHE, "static", f), []):
            ind.setdefault(str(r[kc]).strip(), C.INDUSTRY.get(str(r[ki]).strip().zfill(2), "其他"))
    rows, prev, first_seen, spells = [], None, {}, []
    for t, x in D.items():
        w = {c: wt for c, _, _, wt in x["stocks"]}
        sh_u = {c: s / x["units"] for c, _, s, _ in x["stocks"]}                        # 每單位持股股數
        px = {c: wt * x["nav"] / s for c, _, s, wt in x["stocks"] if s > 0}             # 推得的收盤價
        nav_u = x["nav"] / x["units"]
        ws = sorted(w.values(), reverse=True)
        r = dict(date=t, n=len(w), stock_w=sum(ws), fut_w=x["fut"], top1=ws[0], top5=sum(ws[:5]), top10=sum(ws[:10]),
                 hhi=sum(v * v for v in ws), w2330=w.get("2330", 0.0), max_other=max([v for c, v in w.items() if c != "2330"], default=0),
                 in150=sum(v for c, v in w.items() if c in off), n_in150=sum(1 for c in w if c in off), nav_bn=x["nav"] / 1e8)
        if prev is not None:
            pw, psh = prev
            allc = set(sh_u) | set(psh)
            # 主動換手：前一天權重依價格漂移後，與今天實際權重的差（單邊 = 差的絕對值和 ÷ 2）；股票以外（現金、期貨）視為不漂移
            gr = {c: px[c] / prev_px[c] for c in pw if c in px and c in prev_px and prev_px[c] > 0}
            drift = {c: pw[c] * gr.get(c, 1.0) for c in pw}
            tot = sum(drift.values()) + (1 - sum(pw.values()))
            drift = {c: v / tot for c, v in drift.items()}
            act = sum(abs(w.get(c, 0) - drift.get(c, 0)) for c in set(w) | set(drift)) / 2
            # 有實際交易的檔數：每單位股數變動 > 該檔部位 1%（排除申購買回造成的等比例微調）
            big = sum(1 for c in allc if abs(sh_u.get(c, 0) - psh.get(c, 0)) > 0.01 * max(sh_u.get(c, 0), psh.get(c, 0)))
            r.update(turnover=act, adds=len(set(w) - set(pw)), drops=len(set(pw) - set(w)), trades=big)
        for c in w:
            first_seen.setdefault(c, t)
        if prev is not None:
            for c in set(prev[0]) - set(w):
                spells.append((c, first_seen.pop(c), t))
        rows.append(r)
        prev, prev_px = (w, sh_u), px
    df = pd.DataFrame(rows).set_index("date")
    df.to_csv(os.path.join(HERE, f"daily_{ETF}.csv"))
    last = list(D)[-1]
    held_days = [(len(pd.bdate_range(a, b)) - 1) for _, a, b in spells]
    lw = {c: wt for c, _, _, wt in D[last]["stocks"]}
    byind = pd.Series({c: v for c, v in lw.items()}).groupby(lambda c: ind.get(c, "其他")).sum().sort_values(ascending=False)
    q = lambda s: f"中位數 {s.median():.3g}，10%–90% {s.quantile(.1):.3g}～{s.quantile(.9):.3g}"
    tq = df.turnover.dropna()
    L = [f"# {ETF} 實際操作行為（{df.index[0]:%Y-%m-%d}～{df.index[-1]:%Y-%m-%d}，{len(df)} 個交易日）", "",
         f"> 來源：{'野村' if ETF == '00980A' else '統一'}投信官網申購買回清單（每日持股），`analyze.py` 計算。"
         "主動換手 = 前一天權重依價格漂移後與今天權重的差（單邊）；「有交易的檔數」只算每單位股數變動 > 1% 的（排除申購買回的等比例微調）。", "",
         "| 項目 | 數值 |", "|---|---|",
         f"| 持股檔數 | {q(df.n)}（最少 {df.n.min()}、最多 {df.n.max()}） |",
         f"| 股票部位 | {q(df.stock_w * 100)} % |",
         f"| 期貨（名目，多方為正） | {q(df.fut_w * 100)} %；有期貨部位的天數 {int((df.fut_w.abs() > 1e-6).sum())} |",
         f"| 股票 + 期貨曝險 | {q((df.stock_w + df.fut_w) * 100)} % |",
         f"| 最大單檔 | {q(df.top1 * 100)} % |",
         f"| 台積電 | {q(df.w2330 * 100)} % |",
         f"| 台積電以外最大單檔 | {q(df.max_other * 100)} %（最大 {df.max_other.max() * 100:.1f}%） |",
         f"| 前 5 大合計 | {q(df.top5 * 100)} % |",
         f"| 前 10 大合計 | {q(df.top10 * 100)} % |",
         f"| 有效檔數（1/HHI） | {q(1 / df.hhi)} |",
         f"| 每日單邊換手（占淨值） | {q(tq * 100)} %；平均 {tq.mean() * 100:.2f}% → 年化約 {tq.mean() * 252:.1f} 倍 |",
         f"| 每日有交易的檔數 | {q(df.trades.dropna())} |",
         f"| 每日新增／出清檔數 | 新增平均 {df.adds.mean():.2f}、出清平均 {df.drops.mean():.2f}（{int(df.adds.sum())} 次新增、{int(df.drops.sum())} 次出清） |",
         f"| 已出清持股的持有天數（交易日） | {q(pd.Series(held_days)) if held_days else '—'}（{len(held_days)} 段） |",
         f"| 權重落在比賽官方 150 檔 | {q(df.in150 * 100)} %；檔數 {q(df.n_in150)} |",
         f"| 規模（億元） | {df.nav_bn.iloc[0]:.0f} → {df.nav_bn.iloc[-1]:.0f} |", "",
         f"## 最新一天（{last:%Y-%m-%d}）產業分布", "", "| 產業 | 權重 |", "|---|---|"] + \
        [f"| {k} | {v * 100:.1f}% |" for k, v in byind.head(10).items()] + \
        ["", f"## 最新一天前 10 大", "", "| 代號 | 名稱 | 權重 | 在官方 150 檔 |", "|---|---|---|---|"] + \
        [f"| {c} | {nm} | {wt * 100:.2f}% | {'是' if c in off else '否'} |" for c, nm, _, wt in sorted(D[last]["stocks"], key=lambda x: -x[3])[:10]] + \
        ["", "## 每月平均", "", "| 月 | 檔數 | 前 10 大 | 台積電 | 期貨 | 每日換手 | 新增 | 出清 |", "|---|---|---|---|---|---|---|---|"]
    m = df.resample("ME").agg(dict(n="mean", top10="mean", w2330="mean", fut_w="mean", turnover="mean", adds="sum", drops="sum"))
    for t, r in m.iterrows():
        L.append(f"| {t:%Y-%m} | {r.n:.1f} | {r.top10 * 100:.1f}% | {r.w2330 * 100:.1f}% | {r.fut_w * 100:.1f}% | {r.turnover * 100:.2f}% | {int(r.adds)} | {int(r.drops)} |")
    open(os.path.join(HERE, f"behavior_{ETF}.md"), "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L[:22]))


if __name__ == "__main__":
    main()
