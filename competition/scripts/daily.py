"""
每日操作 CLI (dry-run; 不會上傳任何東西)。
  python scripts/daily.py fetch     --date 2026-10-26                 # 抓官方日資料到快取 (決策日 = 交易日前一日) + 今天的 OpenAPI 月營收快照
  python scripts/daily.py run       --trade-date 2026-10-27 --first-day
  python scripts/daily.py run       --trade-date 2026-10-28 --datapack C:/path/DataPack.json
  python scripts/daily.py reconcile --trade-date 2026-10-27 --datapack-next C:/path/DataPack_1028.json
  python scripts/daily.py record    --trade-date 2026-10-27 --decision-id <id> --submitted-at 2026-10-26T20:15:00+08:00 [--status sent|unknown|confirmed]
  python scripts/daily.py strategy-doc                                 # Claude 產生 ETF 投資策略說明文件 (官方 Word 格式)
  python scripts/daily.py run --trade-date 2026-10-27 --first-day --llm  # D-Plan 文字由 Claude 改寫 (數字不動)
  python scripts/daily.py run --trade-date 2026-10-27 --datapack C:/path/DataPack.json --events enabled --layers A,B                 # 事件層 (晚上 draft; 是否真的 enabled 由 configs/event_overlay.json allow_enabled 決定)
  python scripts/daily.py run --trade-date 2026-10-27 --datapack C:/path/DataPack.json --events enabled --layers A,B --phase final  # 事件層 (早上複核)
  python scripts/daily.py events-status --trade-date 2026-10-27        # 看最新一次 run 的事件層結果 (event_overlay/summary.json)
  python scripts/daily.py status
"""
import argparse, glob, hashlib, json, os, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import pandas as pd
from src.live import daily as D, feeds as F, datapack as DP, reconcile as RC, flags as FL

ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
a = sub.add_parser("fetch"); a.add_argument("--date", required=True)
b = sub.add_parser("run"); b.add_argument("--trade-date", required=True); b.add_argument("--datapack"); b.add_argument("--first-day", action="store_true")
b.add_argument("--offline", action="store_true"); b.add_argument("--force", action="store_true")
b.add_argument("--llm", action="store_true", help="用 Claude 改寫 D-Plan 文字欄位 (預設走 Claude Code CLI 訂閱額度; RV1_LLM_BACKEND=api 改用 ANTHROPIC_API_KEY 或 .env)")
b.add_argument("--events", choices=["off", "shadow", "enabled"], default=None, help="事件層模式 (enabled 還需 configs/event_overlay.json allow_enabled=true, 否則降為 shadow)")
b.add_argument("--layers", default="", help="事件層層級, 逗號分隔, 例如 A,B")
b.add_argument("--phase", choices=["draft", "final"], default="draft", help="draft = 晚上草稿; final = 早上複核")
b.add_argument("--research-dir", default=None, help="使用既有事件研究目錄 (重現、測試)")
b.add_argument("--replay-dir", default=None, help="離線重播用的研究快取目錄")
sdoc = sub.add_parser("strategy-doc")
c = sub.add_parser("reconcile"); c.add_argument("--trade-date", required=True); c.add_argument("--datapack-next", required=True)
d = sub.add_parser("record"); d.add_argument("--trade-date", required=True); d.add_argument("--decision-id", required=True)
d.add_argument("--submitted-at", required=True); d.add_argument("--status", default="sent")
v = sub.add_parser("resolve"); v.add_argument("--trade-date", required=True); v.add_argument("--received", required=True, choices=("yes", "no"))
sub.add_parser("status")
e = sub.add_parser("events-status"); e.add_argument("--trade-date", required=True)
x = ap.parse_args()


def latest_run(trade_date):
    rs = sorted(glob.glob(os.path.join(D.RUNS, trade_date, "*", "result.json")), key=os.path.getmtime)
    if not rs: sys.exit(f"no run for {trade_date}")
    return rs[-1]


if x.cmd == "fetch":
    for s in ("twse_quotes", "tpex_quotes", "twse_bwibbu", "tpex_pe", "twse_qfiis", "tpex_qfii", "twse_exright", "tpex_exright", *FL.SOURCES):
        try: df, m = F.get(s, x.date, refresh=True); print(s, len(df), m["sha256"][:12])
        except Exception as e: print(s, "FAILED", type(e).__name__, e)
    today = F.now_tw().strftime("%Y-%m-%d")                         # 月營收 OpenAPI 只有最新一期: 每晚存一份「今天」的快照 (記首次出現日)
    for s in ("twse_rev", "tpex_rev"):
        try: df, m = F.get(s, today, refresh=True); print(s, today, len(df), "ym", sorted({str(v.date())[:7] for v in df.ym}), m["sha256"][:12])
        except Exception as e: print(s, today, "FAILED", type(e).__name__, e)
elif x.cmd == "run":
    r = D.run(x.trade_date, x.datapack, first_day=x.first_day, offline=x.offline, force=x.force, llm=x.llm,
              events=x.events, layers=tuple(s for s in x.layers.split(",") if s), phase=x.phase, research_dir=x.research_dir, replay_dir=x.replay_dir)
    keep = ("trade_date", "asof", "decision_id", "status", "notes", "n_orders", "orders_sha256", "est_cash_ratio", "posture", "active_share_min", "dplan_file", "run_dir", "reused", "llm", "event_overlay")
    print(json.dumps({k: r.get(k) for k in keep}, ensure_ascii=False, indent=1, default=str))
    if r.get("self_check"):
        for ck in r["self_check"]: print(("PASS " if ck["ok"] else "FAIL ") + ck["check"], ck["detail"])
elif x.cmd == "events-status":
    rp = latest_run(x.trade_date); r = json.load(open(rp, encoding="utf-8"))
    print("result.json event_overlay:", json.dumps(r.get("event_overlay") or "無事件層 (這次 run 沒有帶 --events)", ensure_ascii=False, indent=1))
    sp = os.path.join(os.path.dirname(rp), "event_overlay", "summary.json")
    if os.path.exists(sp):
        s = json.load(open(sp, encoding="utf-8"))
        for k in ("status", "ai_variant", "submittable_variant", "notes", "accepted", "plan"): print(f"{k}:", json.dumps(s.get(k), ensure_ascii=False, indent=1))
        print("rejected:", len(s.get("rejected", [])))
        print("active:", json.dumps(s.get("active"), ensure_ascii=False))
elif x.cmd == "reconcile":
    rp = latest_run(x.trade_date); r = json.load(open(rp, encoding="utf-8")); rdir = os.path.dirname(rp)
    fz = json.load(open(os.path.join(rdir, "frozen_orders.json"), encoding="utf-8"))
    dpn, _ = DP.load(x.datapack_next)
    st = DP.LedgerState(**json.load(open(os.path.join(rdir, "state.json"), encoding="utf-8")))      # run 當時的官方前日狀態
    exp, rec = RC.expected_settlement(st, fz, r["asof"], x.trade_date, offline=False, official150=D.official150())
    out = RC.reconcile(exp, rec, dpn)
    json.dump(out, open(os.path.join(rdir, "reconcile.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
elif x.cmd == "resolve":                                 # 上一次送出 unknown → 查過平台後補記 (yes = 平台已收件, no = 沒收到)
    print(RC.resolve_unknown(D.RUNS, x.trade_date, received=x.received == "yes"))
elif x.cmd == "record":
    rp = os.path.join(D.RUNS, x.trade_date, x.decision_id.rsplit("-", 1)[-1], "result.json")   # 記錄的是這個 decision 的檔 (不是最新一次 run)
    if not os.path.exists(rp): sys.exit(f"no run {x.decision_id} for {x.trade_date}")
    r = json.load(open(rp, encoding="utf-8")); rdir = os.path.dirname(rp)
    f = os.path.join(rdir, r["dplan_file"]); sha = hashlib.sha256(open(f, "rb").read()).hexdigest()
    ok, why = RC.resubmit_allowed(D.RUNS, x.trade_date, x.decision_id)
    if not ok: sys.exit(f"refused: {why}")
    print(RC.record_submission(D.RUNS, x.trade_date, x.decision_id, sha, x.submitted_at, x.status))
elif x.cmd == "strategy-doc":
    from src.live.strategy_doc import generate
    print(json.dumps(generate(), ensure_ascii=False, indent=1))
elif x.cmd == "status":
    reg = os.path.join(D.RUNS, "registry.jsonl")
    for l in (open(reg, encoding="utf-8").readlines()[-15:] if os.path.exists(reg) else []): print(l.strip())
    for s in RC.read_submissions(D.RUNS)[-10:]: print("SUBMITTED", s)
