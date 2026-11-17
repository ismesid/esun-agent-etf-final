"""
Claude 文字層 (D-Plan 敘述 + ETF 投資策略說明文件)。
原則: LLM 只寫文字, 不碰數字。股數、權重、委託、observations.values 一律由規則引擎決定, LLM 看不到也改不到。
  - 後端: 環境變數 RV1_LLM_BACKEND = cli (預設, 2026-11-17 起; Claude Code `claude -p` 訂閱額度, 見 claude_cli.py) 或 api
  - 金鑰 (api 後端): 環境變數 ANTHROPIC_API_KEY, 或 remediation_v1/.env (已 gitignore; 不得放 configs/)
  - 模型: 環境變數 RV1_LLM_MODEL (預設 claude-opus-5-5)
  - 若金鑰未綁定 workspace: 設 ANTHROPIC_WORKSPACE_ID (Console 的 workspace ID), 會自動加 anthropic-workspace-id header
  - 驗證: 只接受既有欄位 key; 長度符合 schema; 新文字中的每個數字必須出現在原文或事實資料中 (擋住捏造數字); 不合格欄位退回模板
  - 任何 API 錯誤 / 拒答 / 逾時 → 整份退回模板 (不阻擋繳交)
  - 伺服器端 fallback: 預設開啟 (server-side-fallback-2026-07-01, fallbacks="default"), 拒答時由 API 自動改用其他模型
"""
from __future__ import annotations
import copy, json, os, re

RV = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_MODEL = "claude-opus-5-5"
CLI_TIMEOUT_S = 600          # CLI 後端單次呼叫上限 (含 Claude Code 啟動); API 後端沿用 client() 的 120 秒
NUM = re.compile(r"\d+(?:,\d{3}(?!\d))*(?:\.\d+)?")      # 千分位逗號只接受「,三位數」; 「1.945,60日」不會被併成一個數


def load_env():
    """讀 remediation_v1/.env (KEY=VALUE), 不覆蓋已存在的環境變數"""
    p = os.path.join(RV, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def model():
    load_env()
    return os.environ.get("RV1_LLM_MODEL", DEFAULT_MODEL)


def client():
    load_env()
    import anthropic
    ws = os.environ.get("ANTHROPIC_WORKSPACE_ID", "").strip()
    # 金鑰未綁定 workspace 時, API 要求每個請求帶 anthropic-workspace-id header
    return anthropic.Anthropic(timeout=120.0, max_retries=2, default_headers={"anthropic-workspace-id": ws} if ws else None)


def _nums(s):
    return {x.replace(",", "") for x in NUM.findall(s or "")}


def _num_ok(tok, allowed):
    """新數字 tok 若等於事實中的某個數 (容許依 tok 小數位數四捨五入, 以及 ×100 / ÷100 的比例↔百分比換算) → OK"""
    v = float(tok); dec = len(tok.split(".")[1]) if "." in tok else 0; tol = 0.5 * 10 ** (-dec) + 1e-12
    return any(abs(v - a) <= tol or abs(v - a * 100) <= tol or abs(v - a / 100) <= tol for a in allowed)


def _call_json(system, user, schema, effort="medium", max_tokens=16000):
    """回傳 (dict, meta)。用 structured outputs 保證 JSON; 拒答/錯誤 → 例外。後端見 claude_cli.backend()"""
    from . import claude_cli as CLI
    if CLI.backend() == "cli":
        load_env()
        r = CLI.json_call(model(), system=system, user=user, schema=schema, effort=effort, timeout=CLI_TIMEOUT_S, retries=2)
        return json.loads(r.to_dict()["content"][-1]["text"]), dict(model=r.model, input_tokens=int(r.usage.input_tokens),
                                                                  output_tokens=int(r.usage.output_tokens), request_id=r.id)
    import anthropic
    c = client()
    kw = dict(model=model(), max_tokens=max_tokens, system=system, messages=[{"role": "user", "content": user}],
              output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}})
    try:
        r = c.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)
    except TypeError:                                   # 舊版 SDK 不支援 fallbacks 參數 → 不用伺服器端 fallback
        r = c.messages.create(**kw)
    if r.stop_reason == "refusal":
        raise RuntimeError(f"refusal: {getattr(r, 'stop_details', None)}")
    if r.stop_reason == "max_tokens":
        raise RuntimeError("max_tokens reached")
    text = next(b.text for b in r.content if b.type == "text")
    u = r.usage
    return json.loads(text), dict(model=r.model, input_tokens=int(u.input_tokens or 0), output_tokens=int(u.output_tokens or 0),
                                  request_id=getattr(r, "_request_id", None))


# ------------------------------------------------------------------ D-Plan 敘述
LIMITS = {"statement": (5, 500), "logic": (20, 1000), "conclusion": (1, 300), "counter_evidence": (1, 500),
          "risk_check": (1, 300), "reason": (1, 300)}


def _editable(doc):
    """回傳 {key: (路徑, 原文)}; 只有文字欄位"""
    E = {}
    for i, o in enumerate(doc["observations"]):
        E[f"obs.{o['obs_id']}.statement"] = (("observations", i, "statement"), o["statement"])
    mv = doc["market_view"]
    E["market_view.logic"] = (("market_view", None, "logic"), mv["logic"])
    if mv.get("counter_evidence"): E["market_view.counter_evidence"] = (("market_view", None, "counter_evidence"), mv["counter_evidence"])
    for i, x in enumerate(doc["inferences"]):
        for f in ("logic", "conclusion", "counter_evidence"):
            if x.get(f): E[f"inf.{x['inf_id']}.{f}"] = (("inferences", i, f), x[f])
    for i, d in enumerate(doc["decisions"]):
        if d.get("risk_check"): E[f"dec.{d['decision_id']}.risk_check"] = (("decisions", i, "risk_check"), d["risk_check"])
    for i, n in enumerate(doc["no_trade_decisions"]):
        if n.get("reason"): E[f"ntd.{n['ticker']}.reason"] = (("no_trade_decisions", i, "reason"), n["reason"])
    return E


def _field_numbers(doc, key, E):
    """欄位 key 可以使用的數字 (稽核 #2: 不用全文件共用的集合): 該欄位原文 + 它引用的事實。
    obs → 該筆觀察; inf → 該推論各欄原文、前提觀察、引用它的決策與委託; market_view → 依據觀察與 posture;
    dec → 該決策; ntd → 該檔的觀察與引用的推論前提"""
    nums = lambda x: {float(n) for n in _nums(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False))}
    obs = {o["obs_id"]: o for o in doc["observations"]}
    O = lambda ids: set().union(*[nums(obs[i]["values"]) | nums(obs[i]["statement"]) | nums(i) for i in ids if i in obs]) if ids else set()
    sec, ident = key.split(".")[0], key.split(".")[1]
    out = nums(E[key][1])
    if sec == "obs":
        out |= O([ident])
    elif sec == "inf":
        x = next(i for i in doc["inferences"] if i["inf_id"] == ident)
        decs = [d for d in doc["decisions"] if ident in d.get("inference_refs", [])]
        out |= nums({f: x.get(f) for f in ("logic", "conclusion", "counter_evidence")}) | O(x["premise_refs"]) | nums(ident)
        out |= nums(decs) | nums([o for o in doc["orders"] if o["decision_ref"] in {d["decision_id"] for d in decs}])
    elif sec == "market_view":
        mv = doc["market_view"]
        out |= nums({f: mv.get(f) for f in ("logic", "counter_evidence")}) | O(mv["basis_refs"]) | nums(mv["posture"])
    elif sec == "dec":
        d = next(d for d in doc["decisions"] if d["decision_id"] == ident)
        out |= nums({k: d[k] for k in ("ticker", "target_weight", "risk_check") if k in d})
    elif sec == "ntd":
        n = next(n for n in doc["no_trade_decisions"] if n["ticker"] == ident)
        prem = [p for i in doc["inferences"] if i["inf_id"] in n["reason_refs"] for p in i["premise_refs"]]
        out |= nums(n) | O([o["obs_id"] for o in doc["observations"] if o["statement"].startswith(ident + " ")] + prem)
    return out


NARRATE_SYSTEM = """你是台股主動式 ETF 的 AI 基金經理人, 負責撰寫今天「Agent 決策報告」(D-Plan) 的判斷與推論文字, 讓讀者看得懂: 看了什麼 → 讀到什麼 → 怎麼判斷 → 決定做什麼。
今天的買賣、股數、權重已由本 ETF 宣告的四因子規則 (殖利率、外資持股比率、營收驚喜、60 日上漲天數比例; 受限市值基準做指數傾斜) 決定, 你的工作是根據事實說明判斷, 並誠實寫出反方證據。

各欄位怎麼寫:
- observations.statement: 只寫事實, 保留原文所有關鍵數字, 不加判斷。
- market_view.logic: 依據的市場事實 → 研判 (近期基準報酬與漲跌家數代表什麼) → 為什麼維持這個曝險意圖與現金區間; 說明本策略不做擇時。
- market_view.counter_evidence: 什麼情況會讓這個看法失準。
- inferences.logic: 這筆是哪一條規則觸發的 (原文已寫明, 必須保留觸發條件與數字), 這檔的分數主要來自哪些因子、代表什麼樣的公司特性, 以及與 ETF 主題理念的關係。
- inferences.counter_evidence: 這檔最弱的因子或最大的風險; 原文沒有反方證據時, 只能根據提供的因子值寫, 不能憑空推測。
- inferences.conclusion / decisions.risk_check / no_trade_decisions.reason: 簡潔、與原文同義。
- 交易所注意／處置 (topic 為 exchange_flag、exchange_flag_summary 的事實): 照實寫公告機構、日期、款別與處置期間; 在該檔推論的 counter_evidence 揭露, 並說明本 ETF 的交易規則不因交易所標記調整委託; 不得推測公告後的股價走勢。

硬性規則 (違反的欄位會被系統退回原文):
1. 不得改變、質疑或新增任何決策, 不得建議其他股票。
2. 數字只能照抄: 每個欄位只能使用「該欄位原文」或「它引用的事實」裡出現的數字 (允許四捨五入、比例↔百分比), 不得換算成其他單位 (例如億元), 不得自行計算新數字, 不得提到其他股票的代號。
3. 不得捏造新聞、事件、法說會、價格目標、報酬預測或保證; 提供的事實沒有的就不寫。
4. 繁體中文、專業平實; 遵守每個欄位的字數上限; 不要使用 Markdown。"""


def narrate(doc, *, theme=None, philosophy=None):
    """回傳 (新 doc, 報告)。失敗 → (原 doc, 報告含錯誤)"""
    E = _editable(doc)
    facts = dict(observations=[dict(obs_id=o["obs_id"], topic=o.get("topic"), values=o["values"]) for o in doc["observations"]],
                 orders=doc["orders"], decisions=[{k: d[k] for k in ("decision_id", "ticker", "action", "target_weight")} for d in doc["decisions"]],
                 posture=doc["market_view"]["posture"], theme=theme, philosophy=philosophy)
    items = [dict(key=k, field=k.rsplit(".", 1)[-1], max_chars=LIMITS[k.rsplit(".", 1)[-1]][1], text=v[1]) for k, v in E.items()]
    schema = {"type": "object", "additionalProperties": False, "required": ["items"],
              "properties": {"items": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["key", "text"],
                                                                 "properties": {"key": {"type": "string"}, "text": {"type": "string"}}}}}}
    user = ("以下是今日 D-Plan 的事實 (JSON, 不可更動) 與待改寫的文字欄位。請逐一改寫每個 key 的 text, 回傳全部 key。\n\n"
            f"<facts>\n{json.dumps(facts, ensure_ascii=False)}\n</facts>\n\n<fields>\n{json.dumps(items, ensure_ascii=False)}\n</fields>")
    rep = dict(attempted=True, fields=len(E), accepted=0, rejected=[], error=None)
    try:
        out, meta = _call_json(NARRATE_SYSTEM, user, schema)
    except Exception as e:  # noqa: BLE001  — 任何失敗都退回模板, 不阻擋繳交
        rep["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        return doc, rep
    rep.update(meta)
    new = copy.deepcopy(doc)
    for it in out.get("items", []):
        k, t = it.get("key"), (it.get("text") or "").strip()
        if k not in E: rep["rejected"].append((k, "unknown key")); continue
        lo, hi = LIMITS[k.rsplit(".", 1)[-1]]
        if not (lo <= len(t) <= hi): rep["rejected"].append((k, f"length {len(t)}")); continue
        allowed_nums = _field_numbers(doc, k, E)
        bad = [n for n in _nums(t) if not _num_ok(n, allowed_nums)]
        if bad: rep["rejected"].append((k, f"new numbers {sorted(bad)[:5]}")); continue
        (sec, idx, f), _ = E[k]
        if idx is None: new[sec][f] = t
        else: new[sec][idx][f] = t
        rep["accepted"] += 1
    if rep["accepted"]:
        md = new["agent_metadata"]
        md["model_provider"] = "anthropic"; md["model_version"] = (rep.get("model") or model())[:60]
        md["input_tokens"] = rep.get("input_tokens", 0); md["output_tokens"] = rep.get("output_tokens", 0); md["tool_use_count"] = 0
    return new, rep


# ------------------------------------------------------------------ ETF 投資策略說明文件
STRATEGY_SYSTEM = """你是一檔台股主動式 ETF 的 AI 基金經理人, 要為競賽撰寫「ETF 投資策略說明文件」(官方格式三欄)。
只能根據提供的策略規格撰寫, 不得承諾報酬、不得捏造績效數字或未提供的資料。用繁體中文。
欄位限制: name ≤ 20 字 (中文或英文), 開頭須為「主動」二字 (官方範例文件); theme ≤ 50 字; philosophy 100–300 字 (說明投資理念、選股邏輯與風險控管, 要與每日實際規則一致)。"""


def char_len(s):
    return len(re.sub(r"\s", "", s))


def strategy_document(spec: dict):
    schema = {"type": "object", "additionalProperties": False, "required": ["name", "theme", "philosophy"],
              "properties": {"name": {"type": "string"}, "theme": {"type": "string"}, "philosophy": {"type": "string"}}}
    user = f"策略規格 (凍結, 賽中不變):\n{json.dumps(spec, ensure_ascii=False, indent=1)}\n\n請撰寫三個欄位。"
    last = None
    for attempt in range(3):
        out, meta = _call_json(STRATEGY_SYSTEM, user + (f"\n\n上一版不合格: {last}, 請修正。" if last else ""), schema, effort="high")
        n, t, p = char_len(out["name"]), char_len(out["theme"]), char_len(out["philosophy"])
        if n <= 20 and t <= 50 and 100 <= p <= 300 and out["name"].startswith("主動"):
            return out, dict(meta, attempts=attempt + 1, lengths=dict(name=n, theme=t, philosophy=p))
        last = f"字數 name={n}, theme={t}, philosophy={p}; name 開頭須為「主動」(目前 {out['name']!r})"
    raise RuntimeError(f"strategy document length check failed after 3 attempts: {last}")
