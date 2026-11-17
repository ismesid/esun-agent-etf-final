"""
Claude Code CLI 後端 (訂閱額度) 測試: 不呼叫真實 CLI, 以 2026-11-17 實測錄下的 stream-json 輸出當假回應 (替換 claude_cli._spawn)。
  - 網址只取自 WebSearch 工具的結構化結果, 不採用模型或摘要文字
  - 子程序沒有 ANTHROPIC_API_KEY, 帶齊隔離參數, 在空資料夾執行
  - apiKeySource 不是 none (改走 API 計費) / 額度用完 / CLI 失敗 → CLIError
  - research._create 與 llm._call_json 依 RV1_LLM_BACKEND 選後端
"""
import json, os, subprocess, sys
import pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.live import claude_cli as CLI, llm as L
from src.events import research as R

FX = os.path.join(RV, "tests", "fixtures")
SEARCH_STREAM = open(os.path.join(FX, "cli_websearch_stream.jsonl"), encoding="utf-8").read()
JSON_STREAM = open(os.path.join(FX, "cli_json_stream.jsonl"), encoding="utf-8").read()
HOSTS = ["money.udn.com", "news.cnyes.com", "www.cna.com.tw"]


def _structured_urls():
    out = set()
    for line in SEARCH_STREAM.splitlines():
        e = json.loads(line)
        r = e.get("tool_use_result")
        if isinstance(r, dict):
            for x in r.get("results", []):
                if isinstance(x, dict):
                    out |= {c["url"] for c in x["content"]}
    return out


def _fake_run(stdout, rc=0, stderr="", calls=None):
    def run(args, **kw):
        if calls is not None:
            calls.append(dict(args=args, **kw))
        return subprocess.CompletedProcess(args, rc, stdout.encode("utf-8"), stderr.encode("utf-8"))
    return run


def test_search_urls_only_from_structured_results(monkeypatch):
    monkeypatch.setattr(CLI, "_spawn", _fake_run(SEARCH_STREAM))
    r = CLI.search("claude-opus-5-5", system="s", user="u", allowed_domains=HOSTS, max_uses=4, effort="low", timeout=60, retries=0)
    d = r.to_dict()
    res = [b for b in d["content"] if b["type"] == "web_search_tool_result"]
    urls = [it["url"] for b in res for it in b["content"]]
    assert urls and set(urls) <= _structured_urls()
    assert all(it["type"] == "web_search_result" for b in res for it in b["content"])
    assert d["content"][-1]["type"] == "text"                       # 模型文字照錄 (稽核用), 程式不採用
    assert r.usage.server_tool_use.web_search_requests == 1
    assert d["_cli"]["api_key_source"] == "none" and d["_cli"]["stream"]


def test_search_drops_hosts_outside_whitelist(monkeypatch):
    monkeypatch.setattr(CLI, "_spawn", _fake_run(SEARCH_STREAM))
    d = CLI.search("claude-opus-5-5", system="s", user="u", allowed_domains=["www.cna.com.tw"], max_uses=4, effort="low",
                   timeout=60, retries=0).to_dict()
    assert not [it for b in d["content"] if b["type"] == "web_search_tool_result" for it in b["content"]]
    assert d["_cli"]["dropped_urls"] == len(_structured_urls())


def test_subprocess_has_no_api_key_and_isolation_flags(monkeypatch):
    calls = []
    monkeypatch.setattr(CLI, "_spawn", _fake_run(JSON_STREAM, calls=calls))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-should-not-pass")
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "claude-vscode")
    CLI.json_call("claude-opus-5-5", system="s", user="u", schema={"type": "object"}, effort="medium", timeout=60, retries=0)
    c = calls[0]; a = c["args"]
    assert "ANTHROPIC_API_KEY" not in c["env"] and "CLAUDE_CODE_ENTRYPOINT" not in c["env"]
    for flag in ("-p", "--strict-mcp-config", "--no-session-persistence", "--system-prompt-file", "--json-schema"):
        assert flag in a
    assert a[a.index("--setting-sources") + 1] == "local" and a[a.index("--tools") + 1] == ""
    assert a[a.index("--model") + 1] == "claude-opus-5-5"
    assert os.path.isdir(c["cwd"]) is False or os.listdir(c["cwd"]) == []          # 空資料夾 (呼叫後已刪除)


def test_search_allows_only_websearch(monkeypatch):
    calls = []
    monkeypatch.setattr(CLI, "_spawn", _fake_run(SEARCH_STREAM, calls=calls))
    CLI.search("claude-opus-5-5", system="s", user="u", allowed_domains=HOSTS, max_uses=4, effort="low", timeout=60, retries=0)
    a = calls[0]["args"]
    assert a[a.index("--tools") + 1] == "WebSearch" and a[a.index("--allowedTools") + 1] == "WebSearch"
    assert a[a.index("--max-turns") + 1] == "5"


def test_json_call_structured_output_to_text_block(monkeypatch):
    monkeypatch.setattr(CLI, "_spawn", _fake_run(JSON_STREAM))
    r = CLI.json_call("claude-opus-5-5", system="s", user="u", schema={"type": "object"}, effort="medium", timeout=60, retries=0)
    d = r.to_dict()
    assert json.loads(d["content"][-1]["text"]) == {"items": [{"key": "a", "text": "本日暫停一切交易活動。"}]}
    assert r.model == "claude-opus-5-5" and r.stop_reason == "end_turn" and r.usage.output_tokens > 0


def test_input_tokens_include_cache_and_budget_unchanged(monkeypatch):
    """CLI 把輸入大多算成快取寫入; input_tokens 併入快取 (與 API 版同義), 原始數字留在 _cli.raw_usage, Budget 不重複計算"""
    monkeypatch.setattr(CLI, "_spawn", _fake_run(JSON_STREAM))
    r = CLI.json_call("claude-opus-5-5", system="s", user="u", schema={"type": "object"}, effort="medium", timeout=60, retries=0)
    raw = r.to_dict()["_cli"]["raw_usage"]
    total = raw["input_tokens"] + raw["cache_read_input_tokens"] + raw["cache_creation_input_tokens"]
    assert total > raw["input_tokens"] and r.usage.input_tokens == total
    b = R.Budget({"limits": {}, "price_usd_per_mtok": {"input": 4, "output": 20}, "price_usd_per_web_search": 0.01})
    b.add(r.usage)
    assert b.inp == total


def test_api_key_source_must_be_none(monkeypatch):
    bad = JSON_STREAM.replace('"apiKeySource":"none"', '"apiKeySource":"ANTHROPIC_API_KEY"')
    assert bad != JSON_STREAM
    monkeypatch.setattr(CLI, "_spawn", _fake_run(bad))
    with pytest.raises(CLI.CLIError, match="apiKeySource"):
        CLI.json_call("claude-opus-5-5", system="s", user="u", schema={"type": "object"}, effort="medium", timeout=60, retries=0)


def test_usage_limit_raises_without_retry(monkeypatch):
    calls = []
    lim = json.dumps({"type": "result", "subtype": "success", "is_error": True, "result": "Claude AI usage limit reached|1763400000"})
    monkeypatch.setattr(CLI, "_spawn", _fake_run(lim, rc=1, calls=calls))
    with pytest.raises(CLI.CLIError, match="usage limit"):
        CLI.json_call("claude-opus-5-5", system="s", user="u", schema={"type": "object"}, effort="medium", timeout=60, retries=2)
    assert len(calls) == 1


def test_transient_failure_is_retried(monkeypatch):
    outs = iter([("", 1, "connection reset"), (JSON_STREAM, 0, "")])
    calls = []
    def run(args, **kw):
        calls.append(1); o, rc, err = next(outs)
        return subprocess.CompletedProcess(args, rc, o.encode(), err.encode())
    monkeypatch.setattr(CLI, "_spawn", run)
    monkeypatch.setattr(CLI.time, "sleep", lambda s: None)
    CLI.json_call("claude-opus-5-5", system="s", user="u", schema={"type": "object"}, effort="medium", timeout=60, retries=2)
    assert len(calls) == 2


def test_timeout_raises_clierror(monkeypatch):
    def run(args, **kw):
        raise subprocess.TimeoutExpired(args, kw.get("timeout"))
    monkeypatch.setattr(CLI, "_spawn", run)
    with pytest.raises(CLI.CLIError, match="timeout"):
        CLI.json_call("claude-opus-5-5", system="s", user="u", schema={"type": "object"}, effort="medium", timeout=1, retries=0)


# ---------------------------------------------------------------- 接到 research / llm
CFG = {"model": "claude-opus-5-5", "limits": {"api_timeout_s": 300, "api_max_retries": 2}}


def test_research_create_routes_to_cli_search(monkeypatch):
    monkeypatch.setenv("RV1_LLM_BACKEND", "cli")
    monkeypatch.setattr(CLI, "_spawn", _fake_run(SEARCH_STREAM))
    tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 4, "allowed_domains": HOSTS}]
    r = R._create(None, CFG, system=R.SEARCH_SYSTEM, messages=[{"role": "user", "content": "u"}], tools=tools, effort="low", max_tokens=8000)
    assert any(b["type"] == "web_search_tool_result" for b in r.to_dict()["content"])


def test_research_analyze_via_cli(monkeypatch, tmp_path):
    monkeypatch.setenv("RV1_LLM_BACKEND", "cli")
    prop = {"cards": [], "layer_A": [], "layer_B": [], "lift": [], "no_change_note": "無事件", "coverage_notes": ""}
    stream = JSON_STREAM.replace(json.dumps({"items": [{"key": "a", "text": "本日暫停一切交易活動。"}]}, ensure_ascii=False, separators=(",", ":")),
                                 json.dumps(prop, ensure_ascii=False, separators=(",", ":")))
    assert stream != JSON_STREAM
    calls = []
    monkeypatch.setattr(CLI, "_spawn", _fake_run(stream, calls=calls))
    budget = R.Budget({"limits": {"max_wall_seconds": 999, "max_input_tokens_per_day": 10**9, "max_output_tokens_per_day": 10**9,
                                  "max_cost_usd_per_day": 999}, "price_usd_per_mtok": {"input": 4, "output": 20}, "price_usd_per_web_search": 0.01})
    pack = {"companies": [], "pack_hash": "x"}
    out, meta = R.analyze(pack, {}, memory="", cfg=dict(CFG, effort_research="high"), budget=budget, log_dir=str(tmp_path))
    assert out == prop and meta["served_model"] == "claude-opus-5-5" and budget.calls == 1
    rec = json.load(open(tmp_path / "analyze.json", encoding="utf-8"))
    assert rec["response"]["_cli"]["api_key_source"] == "none"
    a = calls[0]["args"]; assert a[a.index("--effort") + 1] == "high"


def test_llm_call_json_via_cli(monkeypatch):
    monkeypatch.setenv("RV1_LLM_BACKEND", "cli")
    monkeypatch.setattr(CLI, "_spawn", _fake_run(JSON_STREAM))
    out, meta = L._call_json("s", "u", {"type": "object"})
    assert out["items"][0]["key"] == "a" and meta["model"] == "claude-opus-5-5" and meta["output_tokens"] > 0


def test_api_backend_still_selectable(monkeypatch):
    monkeypatch.setenv("RV1_LLM_BACKEND", "api")
    class Boom(Exception):
        pass
    def mk():
        raise Boom()
    monkeypatch.setattr(L, "client", mk)
    with pytest.raises(Boom):
        L._call_json("s", "u", {"type": "object"})
    monkeypatch.setattr(CLI, "_spawn", lambda *a, **k: (_ for _ in ()).throw(AssertionError("CLI 不應被呼叫")))
    with pytest.raises(Boom):
        R._create(None, CFG, system="s", messages=[{"role": "user", "content": "u"}], effort="low")


def test_backend_default_is_cli(monkeypatch):
    monkeypatch.delenv("RV1_LLM_BACKEND", raising=False)
    assert CLI.backend() == "cli"
