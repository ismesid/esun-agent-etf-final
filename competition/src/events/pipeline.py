"""
每日事件研究流程 (兩階段)。
  draft (前一晚, 預設 20:00): 官方掃描 → 深度集合新聞搜尋 (Claude web_search) → 受控抓取 → EvidencePack → Claude 研究
  final (交易日早上, 預設 08:00): 重新掃描官方清單; 深度集合中「有新一手文件」的公司再搜尋新聞;
        EvidencePack 文件集合 (source_id+hash) 與 draft 相同 → 沿用 draft 提案 (不再呼叫模型, 但用新 cutoff 重新驗證);
        不同 → 重新研究。盤後草案不會直接當作隔日已確認決策。
  掛鐘截止 (research_with_deadline): draft = limits.max_wall_seconds; final = 到 schedule.final_deadline 為止。
        逾時 → 該研究目錄標 ABANDONED (之後不會被採用), 視為失敗; final 失敗 → 沿用當日最新的 draft 提案 (由驗證器重新驗證)。
  研究提示詞含程式產生的 MEMORY.md (memory.py; AI 唯讀)。
輸出 data_live/events/research/<trade_date>/<phase>_<HHMMSS>/: pack.json、proposal.json、meta.json、MEMORY.md、llm_calls/、fetch_log.json
"""
from __future__ import annotations
import glob, json, os, threading
import pandas as pd
from . import config as C, sources as S, evidence as E, research as R

RDIR = os.path.join(C.EV_ROOT, "research")
ABANDONED = "ABANDONED"


def _docset(pack):
    """文件集合: 官方公告比 (ID, 內容雜湊) — 更正要算新文件; 新聞只比 ID — 同一頁每次抓到的版面雜訊 (上一篇/下一篇) 不算新事件"""
    return sorted({(d["source_id"], pack["doc_index"].get(d["source_id"], {}).get("content_hash") if d["source_type"] == "primary_official" else None)
                   for x in pack["companies"] for d in x["documents"]})


def _fetch_plan(urls, api_ids, limit):
    """要抓的網址 (依 canonical 去重、上限 limit); 列表 API 已取得全文的 (同 source_id) 不再抓 HTML, 免得同一篇新聞兩種版本互相覆蓋"""
    seen, fetch, skipped = set(), [], []
    for u in urls:
        cu = S.canonical(u["url"])
        if cu in seen or len(seen) >= limit: continue
        seen.add(cu)
        (skipped if "N" + S.sha(cu)[:12] in api_ids else fetch).append(u)
    return fetch, skipped


def load_dir(d):
    """已保存的研究目錄 → research dict (只接受完整成功的目錄)"""
    need = [os.path.join(d, f) for f in ("pack.json", "proposal.json", "meta.json")]
    if not all(os.path.exists(p) for p in need) or os.path.exists(os.path.join(d, ABANDONED)): return None
    meta = json.load(open(need[2], encoding="utf-8"))
    if not meta.get("ok"): return None
    return dict(ok=True, dir=d, pack=json.load(open(need[0], encoding="utf-8")), proposal=json.load(open(need[1], encoding="utf-8")), meta=meta)


def latest(trade_date, phase=None):
    ds = sorted(glob.glob(os.path.join(RDIR, trade_date, f"{phase or '*'}_*", "meta.json")), key=os.path.getmtime, reverse=True)
    for m in ds:
        r = load_dir(os.path.dirname(m))
        if r: return r
    return None


def deadline_seconds(phase, cfg, now=None):
    """draft: limits.max_wall_seconds; final: 到今天 schedule.final_deadline 的秒數 (已過 → 0)"""
    s = float(cfg["limits"]["max_wall_seconds"])
    if phase == "final":
        now = now or C.now()
        end = pd.Timestamp(f"{now.date()}T{cfg['schedule']['final_deadline']}:00+08:00")
        s = min(s, max(0.0, (end - pd.Timestamp(now)).total_seconds()))
    return s


def research_with_deadline(seconds, **kw):
    """run_research 放在背景執行緒, 最多等 seconds 秒。逾時 → 研究目錄標 ABANDONED, 回傳失敗。
    final 失敗 (含逾時) → 沿用當日最新 draft 提案 (meta.fallback 註明); 沒有 draft → 失敗"""
    stamp = C.now()
    out = os.path.join(RDIR, kw["trade_date"], f"{kw.get('phase', 'draft')}_{stamp.strftime('%H%M%S')}")
    box = {}
    th = threading.Thread(target=lambda: box.setdefault("r", run_research(out=out, **kw)), daemon=True)
    th.start(); th.join(seconds)
    if th.is_alive():
        os.makedirs(out, exist_ok=True); open(os.path.join(out, ABANDONED), "w").write(f"deadline {seconds:.0f}s at {C.now().isoformat()}\n")
        r = dict(ok=False, error=f"研究超過截止 ({seconds:.0f} 秒) → 放棄", dir=out, meta=dict(ok=False, abandoned=True))
    else:
        r = box.get("r") or dict(ok=False, error="研究執行緒沒有回傳", dir=out, meta={})
    if not r.get("ok") and kw.get("phase") == "final":
        d = latest(kw["trade_date"], "draft")
        if d:
            d["meta"] = dict(d["meta"], fallback=f"final 研究失敗 ({r.get('error')}) → 沿用 draft 提案")
            return d
    return r


def run_research(*, trade_date, asof, prev_trading_day, baseline, first_day, memory, phase="draft", offline=False, replay_dir=None,
                 client=None, session=None, analyze_ctx=None, out=None):
    """baseline: dict(top=[{code, cand_rank, score_rank}], held, pending_buys, target); memory: MEMORY.md 文字。
    回傳 research dict (ok, proposal, pack, meta, error, dir)"""
    cfg = C.load(); budget = R.Budget(cfg); stamp = C.now()
    out = out or os.path.join(RDIR, trade_date, f"{phase}_{stamp.strftime('%H%M%S')}"); os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "MEMORY.md"), "w", encoding="utf-8", newline="\n").write(memory)
    logd = os.path.join(out, "llm_calls"); meta = dict(phase=phase, started_at=stamp.isoformat(), trade_date=trade_date, asof=str(asof))
    names = E.names_map()
    try:
        # 1. 官方
        if offline:
            docs = S.all_docs(); ocov = {f: "OK (offline: 只讀既有快照)" for f in S.OFFICIAL}
        else:
            _, ocov = S.scan_official(session=session); docs = S.all_docs()
        k = cfg["candidate_top_k"]
        deep = [x["code"] for x in baseline["top"][:k]] + [c for c in sorted(baseline["held"]) if c not in {x["code"] for x in baseline["top"][:k]}]
        deep += [c for c in baseline.get("pending_buys", []) if c not in deep]
        # 2. 新聞: (a) 白名單媒體列表/RSS (程式取得, 全深度集合); (b) Claude web_search 只補持股與待買 (成本控制)
        from . import newslists as NL
        draft = latest(trade_date, "draft") if phase == "final" else None
        ws = f"{prev_trading_day}T13:30:00+08:00"
        fetch_log, ncov = [], {}
        if offline:
            ncov = {c: "SEARCHED" for c in deep}       # offline: 只用已快照文件
        else:
            api_docs, cands, lcov = NL.discover(deep, names, ws, cfg=cfg, session=session)
            meta["news_lists"] = lcov
            lists_ok = str(lcov.get("cnyes_tw_stock", "")).startswith("OK") and sum(str(v).startswith("OK") for v in lcov.values()) >= len(lcov) / 2
            ncov = {c: ("SEARCHED" if lists_ok else "INSUFFICIENT_LISTS") for c in deep}
            scope = sorted(set(baseline["held"]) | set(baseline.get("pending_buys", []))) if cfg.get("web_search_scope") == "held_and_pending" else deep
            search_codes = [c for c in deep if c in scope]
            if draft is not None:                       # final: 只搜尋有新一手文件、或 draft 搜尋失敗的公司
                prev_ids = {d["source_id"] for x in draft["pack"]["companies"] for d in x["documents"]}
                newp = {c for d in docs if d["source_type"] == "primary_official" and d["source_id"] not in prev_ids for c in d.get("codes", [])}
                prev_cov = {x["code"]: x.get("news_search") for x in draft["pack"]["companies"]}
                search_codes = [c for c in search_codes if c in newp or prev_cov.get(c) != "SEARCHED"]
            urls = [dict(url=c["url"], src="list:" + c["list"]) for c in cands]
            if search_codes:
                su, scov, errs = R.discover_news([(c, names.get(c, "")) for c in search_codes],
                                                 window_text=f"{prev_trading_day} 13:30 至 {stamp.strftime('%Y-%m-%d %H:%M')} (台灣時間)",
                                                 cfg=cfg, budget=budget, client=client, log_dir=logd, replay_dir=replay_dir, batch=cfg["limits"].get("search_batch", 8))
                meta["search_errors"] = errs
                for c, v in scov.items():
                    if v == "SEARCH_FAILED": ncov[c] = "SEARCH_FAILED"
                urls += [dict(url=u["url"], src="web_search") for u in su]
            fetch, skipped = _fetch_plan(urls, {d["source_id"] for d in api_docs}, cfg["limits"]["max_fetch_docs"])
            fetch_log += [dict(url=u["url"], via=u["src"], ok=True, skipped="列表 API 已取得全文") for u in skipped]
            for u in fetch:
                try:
                    d = S.fetch_news(u["url"], cfg=cfg, session=session); fetch_log.append(dict(url=u["url"], via=u["src"], ok=True, source_id=d["source_id"], coverage=d["coverage"]))
                except Exception as e:  # noqa: BLE001
                    fetch_log.append(dict(url=u["url"], via=u["src"], ok=False, error=f"{type(e).__name__}: {str(e)[:160]}"))
            docs = S.all_docs()
        json.dump(fetch_log, open(os.path.join(out, "fetch_log.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        # 3. EvidencePack (cutoff = 現在; 只含此刻以前取得的文件)
        cutoff = C.now()
        pack = E.build_pack(trade_date=trade_date, asof=asof, prev_trading_day=prev_trading_day, cutoff=cutoff.isoformat(), baseline=baseline,
                            docs=docs, official_coverage=ocov, news_coverage=ncov, names=names, k=k)
        json.dump(pack, open(os.path.join(out, "pack.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        # 4. 研究 (final 且文件集合未變 → 沿用 draft)
        if draft is not None and draft.get("proposal") is not None and _docset(draft["pack"]) == _docset(pack):
            prop = draft["proposal"]; meta.update(reused_draft=draft["dir"], llm=draft["meta"].get("llm"))
        else:
            ctx = analyze_ctx or dict(first_day=first_day, trade_date=trade_date, cutoff=pack["cutoff"], limits=dict(
                layer_A_max_codes=cfg["layer_A"]["max_codes_per_trade_date"]),
                candidates=[dict(code=x["code"], name=names.get(x["code"], ""), cand_rank=x["cand_rank"], in_target=x["code"] in baseline["target"],
                                 held=x["code"] in baseline["held"]) for x in baseline["top"][:k]],
                f4_target=baseline["target"], held=sorted(baseline["held"]), f4_pending_buys=baseline.get("pending_buys", []))
            prop, lm = R.analyze(pack, ctx, memory=memory, cfg=cfg, budget=budget, client=client, log_dir=logd, replay_dir=replay_dir)
            meta["llm"] = lm
        json.dump(prop, open(os.path.join(out, "proposal.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        meta.update(ok=True, budget=budget.summary(), completed_at=C.now().isoformat(), cutoff=pack["cutoff"], pack_hash=pack["pack_hash"],
                    n_docs=len(pack["doc_index"]), official_coverage=ocov)
        json.dump(meta, open(os.path.join(out, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        return dict(ok=True, proposal=prop, pack=pack, meta=meta, dir=out)
    except Exception as e:  # noqa: BLE001 — 研究失敗: 不阻擋基線, 由 overlay 標 DEGRADED
        meta.update(ok=False, error=f"{type(e).__name__}: {str(e)[:300]}", budget=budget.summary(), completed_at=C.now().isoformat())
        json.dump(meta, open(os.path.join(out, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        return dict(ok=False, error=meta["error"], meta=meta, dir=out)
