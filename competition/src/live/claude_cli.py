"""
Claude 呼叫的 CLI 後端 (訂閱額度): 用 Claude Code 的 `claude -p` 取代 Anthropic API, 回傳與 SDK 回應同形狀的物件,
下游 (research 的解析、錄製 _record、離線重播 replay_dir、Budget.add; llm 的 _call_json) 不必改。
2026-11-17 起預設使用 (API 額度用完); 環境變數 RV1_LLM_BACKEND=api 可改回 API。

隔離 (與 ai_branch 回測相同):
  - 每次呼叫在新建的空資料夾執行, 結束即刪除
  - --strict-mcp-config、--setting-sources local (不載入使用者的 hooks、外掛、CLAUDE.md)、--no-session-persistence
  - 子程序環境移除 ANTHROPIC_API_KEY 等: 留著的話 CLI 會改走 API 計費; 並檢查 init 事件的 apiKeySource 必須是 none
兩種呼叫:
  - search(): 只開 WebSearch。網址只取自工具的結構化結果 (tool_use_result.results 的 {title, url}),
    模型文字與搜尋摘要一律不採用; 不在白名單 hostname 的網址丟棄並計數。包成 web_search_tool_result 區塊。
  - json_call(): 不開任何工具, --json-schema → structured_output → text 區塊。
失敗 (額度用完、逾時、CLI 錯誤、apiKeySource 不對) → CLIError; 呼叫端照舊退回模板 / F4。
CLI 沒有 max_tokens、伺服器端拒答 fallback, 搜尋次數以 --max-turns 間接限制。
"""
from __future__ import annotations
import json, os, shutil, subprocess, tempfile, time
from types import SimpleNamespace
from urllib.parse import urlsplit

DROP_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_ENTRYPOINT")
LIMIT_WORDS = ("usage limit", "rate limit", "limit reached", "credit balance", "quota", "429")
DOMAIN_NOTE = "\n\n(工具說明: 搜尋工具名稱是 WebSearch。每次使用時 allowed_domains 一律設為下列網域: {hosts}。最多搜尋 {n} 次。)"


class CLIError(RuntimeError):
    pass


def _spawn(*a, **k):
    """唯一啟動 CLI 的地方 (測試替換這個函式, 不動全域 subprocess)"""
    return subprocess.run(*a, **k)


def backend():
    return (os.environ.get("RV1_LLM_BACKEND") or "cli").strip().lower()


def exe():
    p = os.environ.get("RV1_CLAUDE_EXE") or shutil.which("claude") or os.path.expanduser(os.path.join("~", ".local", "bin", "claude.exe"))
    return p


def _env():
    return {k: v for k, v in os.environ.items() if k not in DROP_ENV}


def _events(stdout):
    ev = []
    for line in stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                ev.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return ev


def _once(args, system, user, timeout):
    """跑一次 CLI → (events, stderr)。系統提示寫進另一個暫存資料夾的檔案, cwd 是空資料夾"""
    with tempfile.TemporaryDirectory(prefix="rv1_cli_cwd_") as cwd, tempfile.TemporaryDirectory(prefix="rv1_cli_in_") as tmp:
        sp = os.path.join(tmp, "system.txt")
        with open(sp, "w", encoding="utf-8") as f:
            f.write(system)
        full = [exe(), "-p", *args, "--system-prompt-file", sp, "--output-format", "stream-json", "--verbose"]
        try:
            p = _spawn(full, input=user.encode("utf-8"), capture_output=True, cwd=cwd, env=_env(), timeout=timeout)
        except subprocess.TimeoutExpired as e:
            raise CLIError(f"timeout {timeout}s") from e
    out = p.stdout.decode("utf-8", errors="replace") if isinstance(p.stdout, bytes) else (p.stdout or "")
    err = p.stderr.decode("utf-8", errors="replace") if isinstance(p.stderr, bytes) else (p.stderr or "")
    ev = _events(out)
    res = next((e for e in reversed(ev) if e.get("type") == "result"), None)
    msg = (str((res or {}).get("result", "")) + " " + err[-1000:]).lower()
    max_turns = (res or {}).get("subtype") == "error_max_turns"           # 搜尋次數用完: 已拿到的結果仍有效
    if res is None or res.get("subtype") not in ("success", "error_max_turns") or ((res.get("is_error") or p.returncode != 0) and not max_turns):
        if any(w in msg for w in LIMIT_WORDS):
            raise CLIError(f"usage limit: {msg[:300]}")
        raise CLIError(f"CLI failed rc={p.returncode} subtype={(res or {}).get('subtype')}: {msg[:300]}")
    init = next((e for e in ev if e.get("type") == "system" and e.get("subtype") == "init"), {})
    if init.get("apiKeySource") != "none":
        raise CLIError(f"apiKeySource={init.get('apiKeySource')!r} (必須是 none = 訂閱額度)")
    return ev, err


def _run(args, system, user, timeout, retries):
    for attempt in range(retries + 1):
        try:
            return _once(args, system, user, timeout)
        except CLIError as e:
            if str(e).startswith("usage limit") or str(e).startswith("apiKeySource") or attempt == retries:
                raise
            time.sleep(10 * (attempt + 1))


def _base(model, effort, tools):
    a = ["--model", model, "--effort", effort, "--tools", tools, "--strict-mcp-config", "--setting-sources", "local", "--no-session-persistence"]
    if tools:
        a += ["--allowedTools", tools]
    return a


def _served_model(res, want):
    mu = res.get("modelUsage") or {}
    if want in mu:
        return want
    return max(mu, key=lambda m: (mu[m] or {}).get("outputTokens", 0)) if mu else want


def _raw_usage(res):
    u = res.get("usage") or {}
    return {k: int(u.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}


def _usage_dict(res, n_search):
    """CLI 會把輸入大多記成快取寫入/讀取; input_tokens 併入快取 (與無快取的 API 呼叫同義), 快取欄位歸 0 免得 Budget 重複計算"""
    u = _raw_usage(res)
    return dict(input_tokens=u["input_tokens"] + u["cache_read_input_tokens"] + u["cache_creation_input_tokens"],
                output_tokens=u["output_tokens"], cache_read_input_tokens=0, cache_creation_input_tokens=0,
                server_tool_use=dict(web_search_requests=n_search))


class Response:
    """SDK 回應的替身: .model .stop_reason .usage .content .to_dict()"""
    def __init__(self, d):
        self._d = d
        self.model, self.stop_reason, self.id = d["model"], d["stop_reason"], d["id"]
        u = d["usage"]
        self.usage = SimpleNamespace(**{k: v for k, v in u.items() if k != "server_tool_use"},
                                     server_tool_use=SimpleNamespace(**u["server_tool_use"]))
        self.content = [SimpleNamespace(**b) for b in d["content"]]
        self._request_id = d["id"]

    def to_dict(self):
        return self._d


def _response(ev, content, model, n_search, extra):
    res = next(e for e in reversed(ev) if e.get("type") == "result")
    init = next((e for e in ev if e.get("type") == "system" and e.get("subtype") == "init"), {})
    d = dict(id=res.get("session_id") or res.get("uuid"), type="message", role="assistant", model=_served_model(res, model),
             stop_reason="end_turn", content=content, usage=_usage_dict(res, n_search),
             _cli=dict(backend="claude_cli", claude_code_version=init.get("claude_code_version"), api_key_source=init.get("apiKeySource"),
                       tools=init.get("tools"), subtype=res.get("subtype"), num_turns=res.get("num_turns"),
                       duration_ms=res.get("duration_ms"), equiv_cost_usd=res.get("total_cost_usd"), model_usage=res.get("modelUsage"),
                       raw_usage=_raw_usage(res), **extra))
    return Response(d)


def search(model, *, system, user, allowed_domains, max_uses, effort, timeout, retries):
    hosts = sorted(set(allowed_domains))
    sysx = system + DOMAIN_NOTE.format(hosts=json.dumps(hosts, ensure_ascii=False), n=max_uses)
    args = _base(model, effort, "WebSearch") + ["--max-turns", str(int(max_uses) + 1)]
    ev, _ = _run(args, sysx, user, timeout, retries)
    blocks, n_search, dropped, texts = [], 0, 0, []
    for e in ev:
        if e.get("type") == "assistant":
            for b in (e.get("message") or {}).get("content") or []:
                if b.get("type") == "tool_use" and b.get("name") == "WebSearch":
                    n_search += 1
                elif b.get("type") == "text" and b.get("text"):
                    texts.append(b["text"])
        r = e.get("tool_use_result") if e.get("type") == "user" else None
        if isinstance(r, dict):
            for x in r.get("results") or []:
                if not isinstance(x, dict):
                    continue                                   # 搜尋摘要文字 (另一個模型寫的) → 不採用
                items = []
                for it in x.get("content") or []:
                    url = (it or {}).get("url")
                    if not url:
                        continue
                    if (urlsplit(url).hostname or "").lower() not in hosts:
                        dropped += 1; continue
                    items.append(dict(type="web_search_result", url=url, title=it.get("title", ""), page_age=None))
                blocks.append(dict(type="web_search_tool_result", tool_use_id=x.get("tool_use_id"), content=items))
    content = blocks + [dict(type="text", text=texts[-1] if texts else "")]
    return _response(ev, content, model, n_search, dict(dropped_urls=dropped, system_note=DOMAIN_NOTE.strip(), stream=ev))


def json_call(model, *, system, user, schema, effort, timeout, retries):
    args = _base(model, effort, "") + ["--json-schema", json.dumps(schema, ensure_ascii=False, separators=(",", ":"))]
    ev, _ = _run(args, system, user, timeout, retries)
    res = next(e for e in reversed(ev) if e.get("type") == "result")
    if res.get("structured_output") is None:
        raise CLIError("no structured_output")
    text = json.dumps(res["structured_output"], ensure_ascii=False)
    return _response(ev, [dict(type="text", text=text)], model, 0, dict(stream=[e for e in ev if e.get("type") in ("system", "result")]))


def create(model, *, system, messages, tools=None, effort="medium", output_format=None, timeout=300, retries=2):
    """research._create 的 CLI 版: web_search 工具 → search(); json_schema 輸出 → json_call()"""
    if len(messages) != 1 or messages[0].get("role") != "user" or not isinstance(messages[0].get("content"), str):
        raise CLIError("CLI 後端只支援單一 user 文字訊息")
    user = messages[0]["content"]
    ws = next((t for t in tools or [] if t.get("name") == "web_search"), None)
    if ws:
        return search(model, system=system, user=user, allowed_domains=ws.get("allowed_domains") or [], max_uses=ws.get("max_uses", 4),
                      effort=effort, timeout=timeout, retries=retries)
    if output_format and output_format.get("type") == "json_schema":
        return json_call(model, system=system, user=user, schema=output_format["schema"], effort=effort, timeout=timeout, retries=retries)
    raise CLIError("CLI 後端只支援 web_search 或 json_schema 呼叫")
