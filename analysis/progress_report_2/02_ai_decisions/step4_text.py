"""02 步驟 4：文字層。模板 D-Plan vs 送件 D-Plan，逐欄以規則分類（定義見 README「步驟 4」）。"""
import json
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RV = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117/repo_資料探勘/remediation_v1"
OUT = HERE / "outputs"
TEXT_ROOTS = ("observations", "market_view", "inferences", "decisions", "no_trade_decisions")
MARKERS = ["代表", "顯示", "屬", "類型", "符合", "一致", "理念", "研判", "可能", "將", "仰賴", "依賴", "支撐", "集中",
           "風險", "影響"]
NUM = re.compile(r"\d{4}-\d{2}-\d{2}|\d+(?:\.\d+)?%?")
PUNCT = re.compile(r"[\s,，。.;；:：、()（）\[\]﹝﹞「」/\-–—]+")


def jload(p):
    return json.load(open(p, encoding="utf-8"))


def walk(x, path=""):
    """回傳 {路徑: 值}，只展開 dict 與 list。"""
    out = {}
    if isinstance(x, dict):
        for k, v in x.items():
            out.update(walk(v, f"{path}/{k}"))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            out.update(walk(v, f"{path}[{i}]"))
    else:
        out[path] = x
    return out


def tokens(s):
    return {x.rstrip("%") for x in NUM.findall(s)}  # % 只是格式：4.613 與 4.613% 視為同一數字


def classify(t, c, template_all):
    labels, new_tok = [], sorted(tokens(c) - tokens(t))
    if PUNCT.sub("", t) == PUNCT.sub("", c):
        return ["只改標點空白"], [], []
    if new_tok:
        labels.append("補充事實")
    if any(c.count(m) > t.count(m) for m in MARKERS):
        labels.append("新增判斷")
    if not labels:
        labels = ["改寫字句"]
    untraced = [x for x in new_tok if x not in template_all]
    return labels, new_tok, untraced


def main():
    daily = pd.read_csv(OUT / "step12_daily.csv")
    eff = daily[daily.effective]
    rows, fields, days = [], [], []
    for r in eff.itertuples():
        rd = RV / "runs" / r.trade_date / r.run
        fp = next(rd.glob("D-Plan_*.json"))
        tps = list(rd.glob("template_D-Plan_*.json"))
        C = jload(fp)
        T = jload(tps[0]) if tps else C  # 11/13 起沒有模板檔：送件版就是模板
        tw, cw = walk(T), walk(C)
        template_all = json.dumps(T, ensure_ascii=False)
        # 委託與數值欄位不可被文字層改動
        num_same = all(tw.get(k) == cw.get(k) for k in set(tw) | set(cw)
                       if (k.startswith("/orders") or k.startswith("/decisions")) and not isinstance(tw.get(k, cw.get(k)), str))
        orders_same = T.get("orders") == C.get("orders")
        changed = 0
        cnt = {"補充事實": 0, "新增判斷": 0, "只改標點空白": 0, "改寫字句": 0}
        n_text = 0
        for k in sorted(set(tw) | set(cw)):
            if not k.lstrip("/").startswith(TEXT_ROOTS):
                continue
            t, c = tw.get(k), cw.get(k)
            if not isinstance(t, str) and not isinstance(c, str):
                continue
            n_text += 1
            if t == c:
                continue
            changed += 1
            labels, new_tok, untraced = classify(t or "", c or "", template_all)
            for lb in labels:
                cnt[lb] += 1
            fields.append(dict(trade_date=r.trade_date, field=k, labels="+".join(labels), new_tokens=" ".join(new_tok),
                               untraced_tokens=" ".join(untraced), template=t, final=c))
        meta = C.get("agent_metadata", {})
        fallback = meta.get("model_provider") != "anthropic" or changed == 0
        days.append(dict(trade_date=r.trade_date, gap_day=r.gap_day, has_template_file=bool(tps), model_provider=meta.get("model_provider"),
                         model_version=meta.get("model_version"), fallback_to_template=fallback,
                         n_text_fields=n_text, n_changed=changed, 補充事實=cnt["補充事實"], 新增判斷=cnt["新增判斷"],
                         只改標點空白=cnt["只改標點空白"], 改寫字句=cnt["改寫字句"],
                         n_untraced_fields=sum(1 for f in fields if f["trade_date"] == r.trade_date and f["untraced_tokens"]),
                         orders_same=orders_same, decision_numbers_same=num_same))
    dd, fd = pd.DataFrame(days), pd.DataFrame(fields)
    dd.to_csv(OUT / "step4_text_daily.csv", index=False, encoding="utf-8-sig")
    fd.to_csv(OUT / "step4_text_fields.csv", index=False, encoding="utf-8-sig")
    ai = dd[~dd.fallback_to_template]
    summ = dict(
        days=int(len(dd)), ai_rewrite_days=ai.trade_date.tolist(),
        fallback_days=dd[dd.fallback_to_template].trade_date.tolist(),
        totals_ai_days=dict(text_fields=int(ai.n_text_fields.sum()), changed=int(ai.n_changed.sum()),
                            補充事實=int(ai["補充事實"].sum()), 新增判斷=int(ai["新增判斷"].sum()),
                            只改標點空白=int(ai["只改標點空白"].sum()), 改寫字句=int(ai["改寫字句"].sum()),
                            補充事實且新增判斷=int(fd[fd.trade_date.isin(ai.trade_date)].labels.eq("補充事實+新增判斷").sum()),
                            untraced_fields=int(ai.n_untraced_fields.sum())),
        untraced_fields_detail=fd[fd.untraced_tokens != ""][["trade_date", "field", "untraced_tokens", "final"]].to_dict("records"),
        all_orders_same=bool(dd.orders_same.all()), all_decision_numbers_same=bool(dd.decision_numbers_same.all()),
        untraced_token_counts=pd.Series(" ".join(fd.untraced_tokens).split()).value_counts().head(20).to_dict()
        if len(fd) else {},
    )
    json.dump(summ, open(OUT / "step4_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(dd.to_string())
    print(json.dumps(summ, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
