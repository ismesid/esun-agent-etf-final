"""02 步驟 8-2：產生遮名卡片（代號、公司名、日期遮掉；不含事後報酬），供兩位編碼者盲編。
輸出：outputs/step8_cards_masked.json（主：送件 40 張；補充：未送件）、outputs/step8_cards_key.csv（卡片編號 ↔ 日期／代號，編碼完成前不看）
"""
import glob
import json
import os
import random
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
RV = Path(os.path.abspath(HERE.parents[2] / "data/competition_live/esun-agent-fund_since20261015_20261117/repo_資料探勘/remediation_v1"))
FIELDS = ["event_type", "facts", "interpretation", "novelty", "expectation_comparison", "counter_evidence",
          "alternative_explanations", "unconfirmed", "impact_uncertainty", "evidence_strength", "rationale_vs_f4"]
DATE = re.compile(r"20\d\d[-/年]\d{1,2}[-/月]\d{1,2}日?|\d{1,2}/\d{1,2}|\d{1,2}月\d{1,2}日|1\d\d[/年]\d{1,2}[/月]\d{1,2}日?")


def mask(x, terms):
    s = json.dumps(x, ensure_ascii=False) if not isinstance(x, str) else x
    for t in sorted(terms, key=len, reverse=True):
        if t:
            s = s.replace(t, "公司 A")
    return DATE.sub("[日期]", s)


def main():
    d = pd.read_csv(OUT / "step12_daily.csv")
    used = {f"{r.trade_date}/{r.research_dir}" for r in d[d.effective & ~d.gap_day].itertuples()}
    cards = []
    for pp in sorted(glob.glob(str(RV / "data_live/events/research/*/*/proposal.json"))):
        key = f"{Path(pp).parent.parent.name}/{Path(pp).parent.name}"
        prop = json.load(open(pp, encoding="utf-8"))
        pack = json.load(open(Path(pp).parent / "pack.json", encoding="utf-8"))
        names = {c["code"]: c.get("name", "") for c in pack["companies"]}
        for c in prop["cards"]:
            t = c["ticker"]
            terms = {t, names.get(t, ""), f"{t}-TW", f"{t}.TW"}
            cards.append(dict(set="submitted" if key in used else "unsubmitted", research=key, ticker=t,
                              action=c.get("proposed_action"),
                              text={k: mask(c.get(k), terms) for k in FIELDS}))
    random.seed(20261117)
    random.shuffle(cards)
    for i, c in enumerate(cards):
        c["card_no"] = f"K{i + 1:03d}"
    json.dump([dict(card_no=c["card_no"], set=c["set"], action=c["action"], **c["text"]) for c in cards],
              open(OUT / "step8_cards_masked.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    pd.DataFrame([dict(card_no=c["card_no"], set=c["set"], research=c["research"], ticker=c["ticker"], action=c["action"])
                  for c in cards]).to_csv(OUT / "step8_cards_key.csv", index=False, encoding="utf-8-sig")
    print(pd.Series([c["set"] for c in cards]).value_counts().to_dict())


if __name__ == "__main__":
    main()
