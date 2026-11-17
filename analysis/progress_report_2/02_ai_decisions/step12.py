"""02 步驟 1、2、6：AI 每天做了什麼、有沒有改變委託（標準 2-1）、缺口日。

只讀 PACK 存檔，不呼叫任何 API。輸出到 outputs/。
"""
import collections
import glob
import json
import os
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PACK = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117"
RV = PACK / "repo_資料探勘/remediation_v1"
OUT = HERE / "outputs"
GAP = {"2026-11-12", "2026-11-13", "2026-11-16", "2026-11-17"}  # 事件層失敗的交易日
FIRST = "2026-10-27"


def jload(p):
    return json.load(open(p, encoding="utf-8"))


def rpath(p):
    return RV / p.replace("\\", "/")


def submitted_runs():
    """每個交易日的送件 run（依送件截圖時間排序，最後一個為準）。"""
    out = {}
    for d in sorted(os.listdir(RV / "runs")):
        if not (RV / "runs" / d).is_dir() or not d[:4].isdigit() or d < FIRST:
            continue
        subs = []
        for r in glob.glob(str(RV / "runs" / d / "*")):
            shots = glob.glob(r + "/upload/*submit_submitted.png")
            if shots:
                subs.append((max(os.path.basename(s)[:6] for s in shots), Path(r)))
        out[d] = [r for _, r in sorted(subs)]
    return out


def order_key(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=False)


def main():
    OUT.mkdir(exist_ok=True)
    runs = submitted_runs()
    rows = []
    for d, rs in runs.items():
        assert rs, f"{d} 沒有送件 run"
        for k, r in enumerate(rs):
            s = jload(r / "event_overlay/summary.json")
            f4 = jload(r / "event_overlay/orders_F4.json")["orders"]
            ai = jload(r / "event_overlay/orders_AI.json")["orders"]
            fz = jload(r / "frozen_orders.json")["orders"]
            rd = s.get("research_dir")
            row = dict(trade_date=d, run=r.name, effective=(k == len(rs) - 1), status=s.get("status"),
                       research_ok=s.get("research_ok"), research_dir=rd and rd.split("\\")[-1],
                       gap_day=d in GAP, note="; ".join(s.get("notes") or [])[:160])
            p = rpath(rd) if rd else None
            if p and (p / "proposal.json").exists():
                prop, meta, pack = jload(p / "proposal.json"), jload(p / "meta.json"), jload(p / "pack.json")
                acts = collections.Counter(c.get("proposed_action") for c in prop["cards"])
                row.update(n_candidates=len(pack["companies"]),
                           n_candidates_with_docs=sum(1 for c in pack["companies"] if c.get("documents")),
                           n_docs=meta.get("n_docs"), n_llm_calls=len(os.listdir(p / "llm_calls")),
                           input_tokens=meta["budget"]["input_tokens"], output_tokens=meta["budget"]["output_tokens"],
                           web_searches=meta["budget"].get("web_searches"), est_cost_usd=meta["budget"].get("est_cost_usd"),
                           n_cards=len(prop["cards"]), cards_no_change=acts.get("NO_CHANGE", 0),
                           cards_hold=acts.get("HOLD", 0),
                           cards_other=sum(v for a, v in acts.items() if a not in ("NO_CHANGE", "HOLD")),
                           n_A=len(prop["layer_A"]), n_B=len(prop["layer_B"]), n_lift=len(prop["lift"]))
            acc = s["accepted"]
            row.update(accepted=sum(len(v) for v in acc.values()), rejected=len(s["rejected"]),
                       active_restrictions=len(s.get("active") or []),
                       n_orders_F4=len(f4), n_orders_AI=len(ai),
                       orders_identical=sorted(map(order_key, f4)) == sorted(map(order_key, ai)),
                       ai_equals_frozen=sorted(map(order_key, ai)) == sorted(map(order_key, fz)),
                       shares_F4=sum(o.get("shares", 0) for o in f4))  # 委託只有股數、沒有價格
            rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "step12_daily.csv", index=False, encoding="utf-8-sig")

    # 未送件的研究存檔（只計數）
    used = set(df.research_dir.dropna())
    allr = sorted(glob.glob(str(RV / "data_live/events/research/*/*/proposal.json")))
    other = collections.Counter()
    for pp in allr:
        pr = jload(pp)
        if Path(pp).parent.name not in used:
            other["dirs"] += 1
            for c in pr["cards"]:
                other["cards_" + c["proposed_action"]] += 1
            other["A"] += len(pr["layer_A"]); other["B"] += len(pr["layer_B"]); other["lift"] += len(pr["lift"])
    n_calls_all = len(glob.glob(str(RV / "data_live/events/research/*/*/llm_calls/*.json")))
    # 資料夾名稱（如 final_080040）會跨日重複，用「日期/名稱」當鍵
    dirs_all = [Path(x) for x in glob.glob(str(RV / "data_live/events/research/*/*/"))]
    key = lambda d: f"{d.parent.name}/{d.name}"
    used_k = {f"{r.trade_date}/{r.research_dir}" for r in df.dropna(subset=["research_dir"]).itertuples()}
    with_prop = {key(d) for d in dirs_all if (d / "proposal.json").exists()}
    research_dirs = dict(total=len(dirs_all), with_proposal=len(with_prop),
                         with_proposal_submitted=len(with_prop & used_k), with_proposal_unsubmitted=len(with_prop - used_k),
                         without_proposal=len(dirs_all) - len(with_prop),
                         without_proposal_submitted=len(used_k - with_prop))

    eff = df[df.effective]
    ai_days = eff[~eff.gap_day]
    crit = bool((eff.accepted == 0).all() and eff.orders_identical.all())
    summary = dict(
        n_trade_days=int(len(eff)), n_ai_days=int(len(ai_days)), n_gap_days=int(eff.gap_day.sum()),
        submitted_runs_checked=int(len(df)),
        ai_days_totals=dict(cards=int(ai_days.n_cards.sum()), no_change=int(ai_days.cards_no_change.sum()),
                            hold=int(ai_days.cards_hold.sum()), other=int(ai_days.cards_other.sum()),
                            A=int(ai_days.n_A.sum()), B=int(ai_days.n_B.sum()), lift=int(ai_days.n_lift.sum()),
                            docs_mean=float(ai_days.n_docs.mean()), docs_min=int(ai_days.n_docs.min()),
                            docs_max=int(ai_days.n_docs.max()), llm_calls=int(ai_days.n_llm_calls.sum()),
                            input_tokens=int(ai_days.input_tokens.sum()), output_tokens=int(ai_days.output_tokens.sum()),
                            est_cost_usd=float(ai_days.est_cost_usd.sum())),
        accepted_total=int(df.accepted.sum()), rejected_total=int(df.rejected.sum()),
        all_orders_identical=bool(df.orders_identical.all()), all_ai_equals_frozen=bool(df.ai_equals_frozen.all()),
        criterion_2_1="AI 沒有影響交易" if crit else "有差異",
        unsubmitted_research=dict(other), llm_call_files_all=n_calls_all, research_dirs=research_dirs,
    )
    json.dump(summary, open(OUT / "step12_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(df.drop(columns=["note"]).to_string())
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
