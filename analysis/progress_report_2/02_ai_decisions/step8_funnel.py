"""02 步驟 8-1（漏斗）與 8-3（規則內漏判）。規格見 README 第八節與兩次修訂（關鍵詞、有效證據規則事先寫死）。
輸出：outputs/step8_funnel.csv、outputs/step8_triggers.csv、outputs/step8_summary.json
"""
import json
import os
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
RV = Path(os.path.abspath(HERE.parents[2] / "data/competition_live/esun-agent-fund_since20261015_20261117/repo_資料探勘/remediation_v1"))

# 8-3 關鍵詞（README 寫死）
SERIOUS = r"財測下修|調降財務預測|保留意見|否定意見|無法表示意見|重編|重大訴訟|判決|裁罰|處分|停工|停產|火災|營運中斷|停止買賣|終止上市"
DISPOSE, ATTN = r"處置", r"注意交易資訊"
WS = re.compile(r"[\s​‌‍﻿]")


def valid(d, keys):
    t, e = WS.sub("", d.get("title", "")), WS.sub("", d.get("excerpt", ""))
    if len(t) <= 6 and not any(k in t for k in keys):
        return False
    if e.startswith("熱搜") or len(e) < 30:
        return False
    return True


def main():
    days = pd.read_csv(OUT / "step12_daily.csv")
    days = days[days.effective & ~days.gap_day]
    coder = pd.read_csv(OUT / "step8_coder1.csv").merge(pd.read_csv(OUT / "step8_coder2.csv"), on="card_no", suffixes=("_1", "_2"))
    key = pd.read_csv(OUT / "step8_cards_key.csv", dtype=str)
    coder = coder.merge(key, on="card_no")
    coder["neg_both"] = (coder.judge_1 == "負面") & (coder.judge_2 == "負面")
    coder["neg_any"] = (coder.judge_1 == "負面") | (coder.judge_2 == "負面")
    rows, trig = [], []
    for r in days.itertuples():
        rd = f"{r.trade_date}/{r.research_dir}"
        p = RV / "data_live/events/research" / r.trade_date / r.research_dir
        pack = json.load(open(p / "pack.json", encoding="utf-8"))
        prop = json.load(open(p / "proposal.json", encoding="utf-8"))
        cards = {c["ticker"]: c for c in prop["cards"]}
        for c in pack["companies"]:
            code, name = c["code"], re.sub(r"[\s\*]|-KY$|KY$", "", c.get("name", ""))
            keys = [code] + ([name] if len(name) >= 2 else [])
            docs = [d for d in c["documents"] if str(d.get("in_window")) == "True"]
            v = [d for d in docs if valid(d, keys)]
            rel = [d for d in v if any(k in d.get("title", "") + d.get("excerpt", "") for k in keys)]
            prim = [d for d in rel if d.get("source_type") == "primary_official"]
            txt = lambda d: d.get("title", "") + d.get("excerpt", "")  # noqa: E731
            prim_trig = [d for d in prim if re.search(SERIOUS + "|" + DISPOSE + "|" + ATTN, txt(d))]
            cc = coder[(coder.research == rd) & (coder.ticker == code)]
            grp = "持股" if c.get("held_shares") else ("待買" if c.get("f4_pending_buy") else "其他候選")
            rows.append(dict(trade_date=r.trade_date, code=code, group=grp, in_window=len(docs) > 0, valid=len(v) > 0,
                             relevant=len(rel) > 0, primary=len(prim) > 0, primary_trigger=len(prim_trig) > 0,
                             card=code in cards, card_neg_both=bool(cc.neg_both.any()), card_neg_any=bool(cc.neg_any.any()),
                             proposal=False, accepted=False,
                             n_docs_in_window=len(docs), n_valid=len(v), n_relevant=len(rel), n_primary=len(prim)))
            # 8-3：持股或待買 × 關鍵詞觸發（一手或只有新聞）
            if grp in ("持股", "待買"):
                for d in rel:
                    t = txt(d)
                    kind = ("處置" if re.search(DISPOSE, t) else "注意" if re.search(ATTN, t) else
                            "嚴重事件" if re.search(SERIOUS, t) else None)
                    if kind is None:
                        continue
                    first = d.get("source_type") == "primary_official"
                    if kind == "注意":
                        cls = "規則禁止（價格觸發）"
                    elif kind == "處置":
                        cls = "規則允許暫緩買進（模型漏判）" if grp == "待買" else "規則禁止減碼（暫緩買進無實際效果）"
                    else:
                        cls = ("規則允許減碼（模型漏判）" if first and grp == "持股" else
                               "規則允許暫緩買進（模型漏判）" if grp == "待買" else "規則禁止（只有新聞）")
                    trig.append(dict(trade_date=r.trade_date, code=code, group=grp, kind=kind, first_hand=first, cls=cls,
                                     keyword=re.search(SERIOUS + "|" + DISPOSE + "|" + ATTN, t).group(0),
                                     title=d.get("title", "")[:80], card=code in cards,
                                     card_action=cards.get(code, {}).get("proposed_action")))
    F, T = pd.DataFrame(rows), pd.DataFrame(trig)
    F.to_csv(OUT / "step8_funnel.csv", index=False, encoding="utf-8-sig")
    T.to_csv(OUT / "step8_triggers.csv", index=False, encoding="utf-8-sig")
    stages = ["in_window", "valid", "relevant", "primary", "primary_trigger", "card", "card_neg_any", "card_neg_both", "proposal", "accepted"]
    funnel = {"all": {"candidates": len(F), **{s: int(F[s].sum()) for s in stages}}}
    for g, x in F.groupby("group"):
        funnel[g] = {"candidates": len(x), **{s: int(x[s].sum()) for s in stages}}
    # 有卡片但沒有窗口內有效相關證據、或有一手觸發卻沒卡片
    summ = dict(funnel=funnel,
                cards_without_relevant_evidence=int((F.card & ~F.relevant).sum()),
                primary_trigger_without_card=F[F.primary_trigger & ~F.card][["trade_date", "code", "group"]].to_dict("records"),
                triggers=dict(n=len(T), by_class=T.groupby("cls").size().to_dict() if len(T) else {},
                              by_class_unique_stockday=(T.drop_duplicates(["trade_date", "code", "cls"]).groupby("cls").size().to_dict()
                                                        if len(T) else {})),
                coder_agreement=dict(n=len(coder[coder.card_no.isin(pd.read_csv(OUT / "step8_coder1.csv").card_no)]),
                                     neg_coder1=int((coder.judge_1 == "負面").sum()), neg_coder2_on40=int(
                                         coder[coder.card_no.isin(pd.read_csv(OUT / "step8_coder1.csv").card_no)].judge_2.eq("負面").sum()),
                                     neg_both=int(coder.neg_both.sum())))
    json.dump(summ, open(OUT / "step8_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
