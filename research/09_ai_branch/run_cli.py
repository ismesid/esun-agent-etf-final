r"""
逐日呼叫 claude -p（訂閱額度），存輸入、輸出、模型、雜湊；已完成的日子跳過，中斷後可續跑。
  python run_cli.py --tag sonnet --from 2026-07-31 --to 2026-11-06
  python run_cli.py --tag opus   --from 2026-10-26 --to 2026-11-06
每個 tag 是一條獨立的決策鏈（AI 看到的「昨日目標組合」是同一 tag 前一天修正後的目標）。
runs\<tag>\<asof>\  input.txt  input_meta.json  cli.json（CLI 原始結果）  output.json（AI 結構化輸出）  fixed.json（程式修正後）  meta.json
隔離：空資料夾 cwd、--tools ""（只剩結構化輸出）、--strict-mcp-config、--setting-sources local（不載入使用者的 hooks、外掛、CLAUDE.md）。
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, subprocess, sys, time
import common as C
import build_inputs as B
import validate as V

CLAUDE = r"C:\Users\E2546\.local\bin\claude.exe"
MODELS = {"sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}
EFFORT = "high"
ISO = os.path.join(C.AI, "cli_cwd")                      # 空資料夾
TIMEOUT_S = 1500


class UsageLimit(RuntimeError):
    pass


def cli_args(model: str, schema_txt: str, prompt: str = B.PROMPT) -> list[str]:
    return [CLAUDE, "-p", "--model", model, "--effort", EFFORT, "--tools", "", "--strict-mcp-config", "--no-session-persistence",
            "--setting-sources", "local", "--system-prompt-file", prompt, "--json-schema", schema_txt, "--output-format", "json"]


def call(model: str, text: str, prompt: str = B.PROMPT, schema: str = B.SCHEMA) -> dict:
    iso = f"{ISO}_{model}"                                # 每個模型一個空資料夾（兩條鏈可同時跑）
    os.makedirs(iso, exist_ok=True)
    assert not os.listdir(iso), f"{iso} 必須是空資料夾"
    schema_txt = json.dumps(C.jload(schema), ensure_ascii=False, separators=(",", ":"))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_CODE_ENTRYPOINT", "ANTHROPIC_API_KEY"))}   # 用訂閱登入, 不用 API 金鑰
    t0 = time.time()
    p = subprocess.run(cli_args(model, schema_txt, prompt), input=text.encode("utf-8"), capture_output=True, cwd=iso, env=env, timeout=TIMEOUT_S)
    secs = round(time.time() - t0, 1)
    out = p.stdout.decode("utf-8", errors="replace").strip()
    try:
        j = json.loads(out.splitlines()[-1]) if out else {}
    except json.JSONDecodeError:
        j = {}
    err = p.stderr.decode("utf-8", errors="replace")[-2000:]
    j["_wall_s"], j["_returncode"], j["_stderr"] = secs, p.returncode, err
    msg = (str(j.get("result", "")) + " " + err).lower()
    if j.get("is_error") or p.returncode != 0 or "structured_output" not in j:
        if any(k in msg for k in ("usage limit", "rate limit", "limit reached", "credit", "quota", "429")):
            raise UsageLimit(msg[:300])
        raise RuntimeError(f"CLI 失敗 rc={p.returncode}: {msg[:500]}")
    return j


def tool_check(j: dict, model: str) -> list[str]:
    """防偷看：不得有任何網路工具、權限拒絕；主模型必須是指定模型"""
    probs = []
    stu = (j.get("usage") or {}).get("server_tool_use") or {}
    if stu.get("web_search_requests") or stu.get("web_fetch_requests"):
        probs.append(f"server_tool_use {stu}")
    if j.get("permission_denials"):
        probs.append(f"permission_denials {j['permission_denials']}")
    mu = j.get("modelUsage") or {}
    if model not in mu:
        probs.append(f"主模型不在 modelUsage：{list(mu)}")
    for m, u in mu.items():
        if u.get("webSearchRequests"):
            probs.append(f"{m} webSearchRequests {u['webSearchRequests']}")
    return probs


def f4_order(asof: str) -> list[str]:
    import market as M
    from src.engine.decide import candidate_order
    inp = M.day_inputs(asof)
    snap = C.D.make_snapshot(inp, asof, C.next_td(asof))
    return candidate_order(snap, C.D.CFG)


def day(tag: str, asof: str, prev: dict | None) -> dict:
    import market as M
    d = os.path.join(C.RUNS, tag, asof)
    fx = os.path.join(d, "fixed.json")
    if os.path.exists(fx):
        return C.jload(fx)
    os.makedirs(d, exist_ok=True)
    model = MODELS[tag]
    text, imeta = B.build(asof, prev)
    with open(os.path.join(d, "input.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    C.jdump(imeta, os.path.join(d, "input_meta.json"))
    cj = C.jload(os.path.join(d, "cli.json"))
    if not (cj and cj.get("_input_sha256") == imeta["input_sha256"] and cj.get("_model") == model):
        cj = None
        for attempt in range(2):
            try:
                cj = call(model, text); break
            except UsageLimit:
                raise
            except (RuntimeError, subprocess.TimeoutExpired) as e:
                print(f"  {asof} 第 {attempt + 1} 次失敗：{str(e)[:200]}", flush=True)
                if attempt == 1:
                    raise
                time.sleep(20)
        cj.update(_input_sha256=imeta["input_sha256"], _model=model, _at=dt.datetime.now(C.TZ).isoformat())
        C.jdump(cj, os.path.join(d, "cli.json"))
    out = cj["structured_output"]
    C.jdump(out, os.path.join(d, "output.json"))
    probs = tool_check(cj, model)
    mt = M.market_table(asof)
    fixed = V.fix(out, B.news_lookup(text), mt, f4_order(asof), set((prev or {}).get("weights", {})))
    fixed.update(asof=asof, trade_date=imeta["trade_date"], tool_problems=probs)
    meta = dict(tag=tag, model=model, effort=EFFORT, cli_version=subprocess.run([CLAUDE, "--version"], capture_output=True, text=True).stdout.strip(),
                system_sha256=C.sha256_file(B.PROMPT), schema_sha256=C.sha256_file(B.SCHEMA), input_sha256=imeta["input_sha256"],
                output_sha256=C.sha256_text(json.dumps(out, ensure_ascii=False, sort_keys=True)), wall_s=cj.get("_wall_s"),
                duration_api_ms=cj.get("duration_api_ms"), usage=cj.get("usage"), modelUsage=cj.get("modelUsage"), num_turns=cj.get("num_turns"),
                tool_problems=probs, cli_args=cli_args(model, "<schema_B.json>")[1:])
    C.jdump(meta, os.path.join(d, "meta.json"))
    C.jdump(fixed, fx)
    return fixed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True, choices=list(MODELS))
    ap.add_argument("--from", dest="a", required=True)
    ap.add_argument("--to", dest="b", required=True)
    ap.add_argument("--max-days", type=int, default=999)
    a = ap.parse_args()
    if not os.path.exists(B.SCHEMA):
        C.jdump(B.schema(), B.SCHEMA)
    days = C.td_list(a.a, a.b)
    prev, n = None, 0
    # 鏈的起點：from 前一天若已有結果就接上（續跑），否則從空組合開始
    all_done = sorted(x for x in os.listdir(os.path.join(C.RUNS, a.tag))) if os.path.isdir(os.path.join(C.RUNS, a.tag)) else []
    before = [x for x in all_done if x < days[0] and os.path.exists(os.path.join(C.RUNS, a.tag, x, "fixed.json"))]
    if before and before[-1] == C.td_shift(days[0], -1):
        prev = C.jload(os.path.join(C.RUNS, a.tag, before[-1], "fixed.json"))
    for asof in days:
        done = os.path.exists(os.path.join(C.RUNS, a.tag, asof, "fixed.json"))
        if not done and n >= a.max_days:
            break
        try:
            t0 = time.time()
            fx = day(a.tag, asof, prev)
        except UsageLimit as e:
            print(f"額度用完，停在 {asof}：{e}", flush=True); return 3
        if not done:
            n += 1
            st = fx["stats"]
            print(f"{asof} {a.tag} {time.time() - t0:5.0f}s  持股 {len(fx['weights'])} 現金 {fx['cash']:.2f}  ±2 {fx['n_strong_raw']}（作廢 {st['void_strong']}）"
                  f"  避開 {len(fx['avoid'])}  題材 {len(fx['themes'])}  引用 {st['quotes_ok']}/{st['quotes']}  修正 {len(fx['fixes'])}"
                  + (f"  工具問題 {fx['tool_problems']}" if fx["tool_problems"] else ""), flush=True)
        prev = fx
    return 0


if __name__ == "__main__":
    sys.exit(main())
