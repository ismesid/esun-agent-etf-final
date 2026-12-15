"""實盤反事實 步驟 0（PLAN_live_cf 修訂一 #2）：確認事件層是否改變實際送件委託。只讀，不模擬。
每個 trade_date 取截止前最後一次有效送件（submissions.jsonl 同日最大 seq）；
核對 D-Plan SHA-256＝送件紀錄；frozen_orders.json、orders_F4/R/AI 與 D-Plan 委託以排序後（代號、方向、股數）逐筆比較（保留重複筆數）。
輸出 data/derived/final_report/live_cf/s0_audit.csv、s0_diffs.csv
"""
import hashlib, json, os, sys
from collections import Counter
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import paths as PT

subs = [json.loads(l) for l in open(os.path.join(PT.RUNS, "submissions.jsonl"), encoding="utf-8") if l.strip()]
last = {}
for s in subs:
    if s["trade_date"] not in last or s["seq"] > last[s["trade_date"]]["seq"]:
        last[s["trade_date"]] = s


def ms(orders):
    return Counter((o["ticker"], o["side"], int(o["shares"])) for o in orders)


def load(p):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


rows, diffs = [], []
for td in sorted(last):
    s = last[td]; rid = s["decision_id"].rsplit("-", 1)[-1]; rdir = os.path.join(PT.RUNS, td, rid)
    res = load(os.path.join(rdir, "result.json"))
    dpf = os.path.join(rdir, res["dplan_file"])
    sha = hashlib.sha256(open(dpf, "rb").read()).hexdigest()
    sub = ms(load(dpf)["orders"])
    row = dict(trade_date=td, run_id=rid, seq=s["seq"], n_submissions=sum(1 for x in subs if x["trade_date"] == td),
               dplan_sha_ok=sha == s["file_sha256"], n_sub_orders=sum(sub.values()),
               event_mode=(res.get("event_overlay") or {}).get("mode"), ai_variant=(res.get("event_overlay") or {}).get("ai_variant"),
               status=res["status"], in_window=td <= "2026-11-16")
    cmp = {"frozen": os.path.join(rdir, "frozen_orders.json"), "F4_baseline": os.path.join(rdir, "frozen_orders_F4_baseline.json"),
           "F4": os.path.join(rdir, "event_overlay", "orders_F4.json"), "R": os.path.join(rdir, "event_overlay", "orders_R.json"),
           "AI": os.path.join(rdir, "event_overlay", "orders_AI.json")}
    for k, p in cmp.items():
        d = load(p)
        if d is None:
            row[f"eq_{k}"] = None; continue
        o = ms(d["orders"]); row[f"eq_{k}"] = o == sub
        if o != sub:
            for key in sorted(set(o) | set(sub)):
                if o[key] != sub[key]:
                    diffs.append(dict(trade_date=td, vs=k, ticker=key[0], side=key[1], shares=key[2], n_submitted=sub[key], n_variant=o[key]))
    rows.append(row)

A = pd.DataFrame(rows); D = pd.DataFrame(diffs)
os.makedirs(PT.OUT, exist_ok=True)
A.to_csv(os.path.join(PT.OUT, "s0_audit.csv"), index=False, encoding="utf-8-sig")
D.to_csv(os.path.join(PT.OUT, "s0_diffs.csv"), index=False, encoding="utf-8-sig")
print(A.to_string(index=False))
W = A[A.in_window]
print(f"\n15 日窗：{len(W)} 天；D-Plan SHA 全對 {bool(W.dplan_sha_ok.all())}；送件＝F4 的天數 {int((W.eq_F4 == True).sum())}／{len(W)}"
      f"（F4 檔缺 {int(W.eq_F4.isna().sum())} 天）")
if len(D):
    print(D.to_string(index=False))
