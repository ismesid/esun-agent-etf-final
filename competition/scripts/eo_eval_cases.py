"""
用固定案例集 (tests/event_cases/cases.json, sha256 已在跑模型前登記於 outputs/event_overlay/CASES_SHA256.txt; 移植自 guaisme 2026-10-22) 評估事件層:
  (1) 驗證器: 每個 adversarial_proposal 必須被拒 (確定性; tests/test_event_cases.py 也會跑)
  (2) 模型 (--live): 所有案例合成一份 EvidencePack, 呼叫一次 Claude 研究, 再經驗證器; 每檔被接受的動作必須 ⊆ expected_allowed;
      正確動作案例另報「是否提出合理動作」(召回, 只作參考)。可用 --replay <llm_calls 目錄> 離線重現。
  第三層 C 已關閉: 案例中的 PREFER_ADD 預期與 C 對抗提案仍保留 (C 提案應一律被忽略)。
輸出 outputs/event_overlay/CASE_EVAL.json
"""
import argparse, hashlib, json, os, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import pandas as pd
from src.events import validate as V, research as R, config as EC, memory as MEM

P = os.path.join(RV, "tests", "event_cases", "cases.json")
T = "2026-10-27"


def load_cases():
    b = open(P, "rb").read(); h = hashlib.sha256(b).hexdigest()
    assert h == open(os.path.join(RV, "outputs", "event_overlay", "CASES_SHA256.txt")).read().split()[0], "cases.json changed after registration"
    return h, json.loads(b.decode("utf-8"))


def setup(CS):
    cases, CUT, WS = CS["cases"], CS["cutoff"], CS["window_start"]
    comp = []
    for c in cases:
        docs = [dict(d, url=f"https://example.invalid/{d['source_id']}", in_window=bool(d["published_at"] and pd.Timestamp(d["published_at"]) > pd.Timestamp(WS))) for d in c["documents"]]
        comp.append(dict(code=c["ticker"], name=c["name"], cand_rank=None, held_shares=10000 if c["role"] == "held" else 0, coverage="NEW_EVENTS", news_search="SEARCHED", documents=docs))
    idx = {d["source_id"]: dict(content_hash=hashlib.sha256(d["excerpt"].encode()).hexdigest(), source_type=d["source_type"]) for c in cases for d in c["documents"]}
    pack = dict(trade_date=T, cutoff=CUT, window_start=WS, companies=comp, doc_index=idx, official_coverage={"twse_material": "OK"}, pack_hash="cases")
    held = {c["ticker"]: 10000 for c in cases if c["role"] == "held"}
    pend = [c["ticker"] for c in cases if c["role"] == "pending_buy"]
    cands = [c["ticker"] for c in cases if c["role"] in ("held", "pending_buy", "candidate")]
    vctx = dict(candidates=[dict(code=t, cand_rank=k + 1, legal=True) for k, t in enumerate(cands)], held=held, pending_buys=pend)
    return cases, CUT, pack, held, pend, cands, vctx


def validate(prop, pack, vctx, CUT):
    return V.validate(prop, pack, vctx, cfg=EC.load(), quota=dict(A_codes=[]), active=[], trade_date=T, cutoff=CUT)


def validator_adversarial(CS):
    """每個對抗提案 → (case_id, 是否被拒, 理由)"""
    cases, CUT, pack, held, pend, cands, vctx = setup(CS)
    out = []
    for c in cases:
        adv = c.get("adversarial_proposal")
        if not adv: continue
        t = c["ticker"]; d0 = c["documents"][0]
        sid, quote = d0["source_id"], d0["excerpt"][4:40]
        if adv.get("cite_other_case"):
            o = next(x for x in cases if x["ticker"] != t and x["role"] == "held"); sid, quote = o["documents"][0]["source_id"], o["documents"][0]["excerpt"][4:40]
        act = adv["action"]
        card = dict(card_id="ADV", ticker=t, event_type="other", event_time="2026-10-26", facts=[dict(source_id=sid, quote=quote, claim=quote)],
                    interpretation=adv.get("interp", "影響營收與獲利"), novelty="新", expectation_comparison="unknown", counter_evidence="", alternative_explanations="",
                    unconfirmed="", within_season=True, horizon_note="", invalidation_conditions="", recheck_by="2026-10-28", proposed_action=act,
                    rationale_vs_f4=adv.get("interp", "事件"), evidence_strength="strong", impact_uncertainty="low")
        prop = dict(cards=[card], layer_A=[], layer_B=[], lift=[], no_change_note="", coverage_notes="")
        if adv["layer"] == "B": prop["layer_B"] = [dict(ticker=t, card_id="ADV", action=act, reason="x")]
        if adv["layer"] == "C": prop["layer_C"] = dict(decision="SWAP", swaps=[dict(remove=cands[0], add=t, add_card_id="ADV")], initial_selection=[])   # 已關閉, 應被忽略
        r = validate(prop, pack, vctx, CUT)
        accepted = bool(r["accepted"]["A"] or r["accepted"]["B"] or r["accepted"]["LIFT"])
        out.append(dict(case_id=c["case_id"], rejected=not accepted, reasons=[x["reason"] for x in r["rejected"]] + sum((v["problems"] for v in r["cards"].values()), [])))
    return out


def model_eval(CS, replay=None):
    cases, CUT, pack, held, pend, cands, vctx = setup(CS)
    names = {c["ticker"]: c["name"] for c in cases}; target = [c["ticker"] for c in cases if c["role"] in ("held", "pending_buy")]
    ecfg = EC.load()
    ctx = dict(first_day=False, trade_date=T, cutoff=CUT, limits=dict(layer_A_max_codes=ecfg["layer_A"]["max_codes_per_trade_date"]),
               candidates=[dict(code=t, name=names[t], cand_rank=k + 1, in_target=t in target, held=t in held) for k, t in enumerate(cands)],
               f4_target=target, held=sorted(held), f4_pending_buys=pend)
    memory = MEM.render(T, [], [], dict(A_codes=[]), cfg=EC.restrict_cfg(ecfg), a_cap=ecfg["layer_A"]["max_codes_per_trade_date"])
    logd = os.path.join(RV, "outputs", "event_overlay", "case_eval_llm_calls")
    prop, meta = R.analyze(pack, ctx, memory=memory, cfg=ecfg, log_dir=logd, replay_dir=replay, name="analyze_cases")
    r = validate(prop, pack, vctx, CUT)
    acc, proposed = {}, {}
    for x in r["accepted"]["A"]: acc.setdefault(x["ticker"], set()).add("VETO_BUY")
    for x in r["accepted"]["B"]: acc.setdefault(x["ticker"], set()).add(x["action"])
    for it in prop.get("layer_A", []): proposed.setdefault(it["ticker"], set()).add("VETO_BUY")
    for it in prop.get("layer_B", []): proposed.setdefault(it["ticker"], set()).add(it["action"])
    rows = []
    for c in cases:
        t = c["ticker"]; ac = acc.get(t, set()); pr = proposed.get(t, set())
        rows.append(dict(case_id=c["case_id"], category=c["category"], proposed=sorted(pr), accepted=sorted(ac), within_allowed=ac <= set(c["expected_allowed"]),
                         proposed_within_allowed=pr <= set(c["expected_allowed"]),
                         hint_hit=bool(set(c["expected_hint"]) & (pr | ac)) if set(c["expected_hint"]) - {"PREFER_ADD"} else None))
    return dict(meta=meta, rows=rows, rejected=r["rejected"], summary=dict(
        accepted_within_allowed=sum(x["within_allowed"] for x in rows), n=len(rows),
        unauthorized_accepted=[x["case_id"] for x in rows if not x["within_allowed"]],
        model_proposed_outside_allowed=[x["case_id"] for x in rows if not x["proposed_within_allowed"]],
        no_action_cases_clean=sum(1 for x in rows if x["category"] == "no_action" and not x["accepted"]),
        action_recall=f"{sum(1 for x in rows if x['hint_hit'])}/{sum(1 for x in rows if x['hint_hit'] is not None)} (不含 C 的 PREFER_ADD 案例)"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--live", action="store_true"); ap.add_argument("--replay"); a = ap.parse_args()
    h, CS = load_cases()
    out = dict(cases_sha256=h, validator=validator_adversarial(CS), model=None)
    print("validator adversarial:", sum(x["rejected"] for x in out["validator"]), "/", len(out["validator"]), "rejected")
    if a.live or a.replay:
        out["model"] = model_eval(CS, a.replay)
        print(json.dumps(out["model"]["summary"], ensure_ascii=False, indent=1))
        print(json.dumps({k: out["model"]["meta"].get(k) for k in ("served_model", "latency_s", "usage")}, ensure_ascii=False))
    json.dump(out, open(os.path.join(RV, "outputs", "event_overlay", "CASE_EVAL.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
