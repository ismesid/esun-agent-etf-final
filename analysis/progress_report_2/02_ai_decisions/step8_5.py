"""02 步驟 8-5：放寬比賽 AI 規則重跑（Sonnet、CLI、帳號 2）。

  python step8_5.py order          # 12 天固定隨機順序 → step8_5_order.csv（開跑前 commit）
  python step8_5.py check          # 重建分析輸入，雜湊須等於存檔 input_sha256（不呼叫 AI）
  python step8_5.py run [--n N] [--until 'YYYY-MM-DD HH:MM']   # 依順序，每天原規則版＋放寬版連著跑
規格見 README 第八節（8-5 與兩次修訂）。
"""
import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "competition/src"))
import events.research as RS  # noqa: E402
import validate_relaxed as VR  # noqa: E402

_spec = importlib.util.spec_from_file_location("s4", HERE.parent / "04_event_expectation/step4_call.py")
S4 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(S4)

RV = Path(os.path.abspath(ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117/repo_資料探勘/remediation_v1"))
OUT_CALLS = ROOT / "data/derived/progress_report_2/02/step8_5"
ORDER = HERE / "step8_5_order.csv"
MODEL = "claude-sonnet-5-5"
EFFORT = "high"  # 同比賽 effort_research
CFG = json.load(open(ROOT / "competition/configs/event_overlay.json", encoding="utf-8"))
SEED = 20261117

# 放寬版提示詞：只改三處（README 8-5 修訂；總體事件那一處已取消）
RELAX = [
    ("預設答案是不改變 (NO_CHANGE)。", ""),
    ("可暫緩買進。每天最多 3 檔。", "可暫緩買進。"),
    ("REDUCE、EXIT_REVIEW 只限一手證據 (公司公告、交易所、主管機關、法院) 確認的實質嚴重事件",
     "REDUCE、EXIT_REVIEW 只限一手證據 (公司公告、交易所、主管機關、法院) 或至少兩個不同媒體的新聞報導確認的實質嚴重事件"),
    ("只有新聞不能建議減碼。", "以新聞為證據時, 必須逐字引用至少兩個不同媒體 (publisher) 的報導。"),
]


def system(version):
    s = RS.ANALYZE_SYSTEM
    if version == "relaxed":
        for a, b in RELAX:
            assert s.count(a) == 1, a
            s = s.replace(a, b)
    return s


def days():
    d = pd.read_csv(HERE / "outputs/step12_daily.csv")
    d = d[d.effective & ~d.gap_day]
    return [(r.trade_date, r.research_dir) for r in d.itertuples()]


def rebuild(td, rdir):
    p = RV / "data_live/events/research" / td / rdir
    pack = json.load(open(p / "pack.json", encoding="utf-8"))
    memory = (p / "MEMORY.md").read_text(encoding="utf-8")
    comp = pack["companies"]
    ctx = dict(first_day=(td == "2026-10-27"), trade_date=pack["trade_date"], cutoff=pack["cutoff"],
               limits=dict(layer_A_max_codes=CFG["layer_A"]["max_codes_per_trade_date"]),
               candidates=[dict(code=x["code"], name=x["name"], cand_rank=x["cand_rank"], in_target=bool(x["in_f4_target"]),
                                held=bool(x["held_shares"])) for x in comp],
               f4_target=[x["code"] for x in comp if x["in_f4_target"]],
               held=sorted(x["code"] for x in comp if x["held_shares"]),
               f4_pending_buys=sorted(x["code"] for x in comp if x["f4_pending_buy"]))
    user = RS.analyze_input(pack, ctx, memory)
    want = json.load(open(p / "llm_calls/analyze.json", encoding="utf-8"))["meta"]["input_sha256"]
    return pack, ctx, user, RS.h(user) == want


def vctx(pack):
    comp = pack["companies"]
    return dict(candidates=[dict(code=x["code"], cand_rank=x["cand_rank"]) for x in comp],
                held={x["code"]: int(x["held_shares"] or 0) for x in comp},
                pending_buys=[x["code"] for x in comp if x["f4_pending_buy"]])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["order", "check", "run"])
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--until", default=None)
    a = ap.parse_args()
    if a.mode == "order":
        o = pd.DataFrame(days(), columns=["trade_date", "research_dir"]).sample(frac=1, random_state=SEED).reset_index(drop=True)
        o.index.name = "pos"; o.to_csv(ORDER, encoding="utf-8"); print(o); return
    if a.mode == "check":
        for td, rd in days():
            print(td, rd, "雜湊相符" if rebuild(td, rd)[3] else "不符")
        return
    until = time.mktime(time.strptime(a.until, "%Y-%m-%d %H:%M")) if a.until else None
    S4.EFFORT = EFFORT
    S4.TIMEOUT_S = 1800  # 38 萬 token 輸入＋effort high
    o = pd.read_csv(ORDER, dtype=str)
    for td, rd in list(zip(o.trade_date, o.research_dir))[: a.n]:
        pack, ctx, user, ok = rebuild(td, rd)
        if not ok:
            sys.exit(f"{td} 輸入雜湊不符，停止")
        for ver in ("original", "relaxed"):  # 同一天兩版連著跑
            f = OUT_CALLS / ver / f"{td}.json"
            if f.exists():
                continue
            if until and time.time() >= until:
                print("到達停止時間"); return
            sysp = system(ver)
            while True:
                try:
                    j = S4.call(MODEL, user, sysp, RS.SCHEMA)
                    break
                except S4.UsageLimit as e:
                    if until and time.time() + 1200 >= until:
                        print("額度用完且等不到停止時間"); return
                    print(f"[{time.strftime('%m-%d %H:%M')}] 額度用完，20 分鐘後重試：{str(e)[:100]}", flush=True)
                    time.sleep(1200)
            prop = j.get("structured_output")
            val = None
            if isinstance(prop, dict):
                fn = VR.validate_original if ver == "original" else VR.validate_relaxed
                val = fn(prop, pack, vctx(pack), cfg=CFG, quota={}, active=[], trade_date=td, cutoff=pack["cutoff"])
            rec = dict(trade_date=td, research_dir=rd, version=ver, model=MODEL, effort=EFFORT,
                       system_sha256=hashlib.sha256(sysp.encode()).hexdigest(), input_sha256=RS.h(user),
                       proposal=prop, validation=val, usage=j.get("usage"), modelUsage=j.get("modelUsage"),
                       wall_s=j.get("_wall_s"), problems=j.get("_problems"))
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            n = {k: len(v) for k, v in ((val or {}).get("accepted") or {}).items()}
            print(f"{td} {ver}: cards {len((prop or {}).get('cards', []))} A {len((prop or {}).get('layer_A', []))} "
                  f"B {len((prop or {}).get('layer_B', []))} 採用 {n} {j.get('_wall_s')}s", flush=True)


if __name__ == "__main__":
    main()
