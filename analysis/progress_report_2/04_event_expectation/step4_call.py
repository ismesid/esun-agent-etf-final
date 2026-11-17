r"""04 步驟 4：呼叫 Claude CLI（本地訂閱額度）。每筆一個新對話、不開任何工具、空資料夾 cwd。

用法：
  python step4_call.py trial                 # 1 筆試呼叫（開發集，不遮名），量 token
  python step4_call.py dev  --prompt v1      # 開發集抽 40 筆 × 兩組
  python step4_call.py test --prompt vN      # 測試集全部，依日期、每天兩組一起（中斷可接續）
  python step4_call.py opus --prompt vN      # 測試集記憶 ≥5 則抽 50 筆 × 兩組，Opus
  python step4_call.py leak --prompt vN      # 遮名輸入抽 50 筆，請 Sonnet 猜公司
結果：data/derived/progress_report_2/04/calls/<tag>/<group>/<T>_<code>.json；已存在就跳過。
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DER = ROOT / "data/derived/progress_report_2/04"
CLAUDE = str(Path(os.environ["USERPROFILE"]) / ".vscode/extensions/anthropic.claude-code-2.1.325-win32-x64/resources/native-binary/claude.exe")
MODELS = {"sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}
EFFORT = "medium"
SEED = 20261117
TIMEOUT_S = 600
CATEGORIES = ["注意股", "處置股", "法說會", "月營收", "財報", "突發事件", "併購", "投資", "處分資產", "重大合約",
              "資本支出", "股利政策", "董監持股", "庫藏股", "其他", "例行公告"]
LONG = {"併購", "投資", "處分資產", "重大合約", "資本支出", "股利政策", "董監持股", "庫藏股"}
HORIZON = {c: (10 if c in LONG else 3) for c in CATEGORIES}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["category", "direction", "confidence", "reason"],
          "properties": {"category": {"type": "string", "enum": CATEGORIES},
                         "direction": {"type": "string", "enum": ["up", "down", "none"]},
                         "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                         "reason": {"type": "string"}}}
LEAK_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["code", "name"],
               "properties": {"code": {"type": "string"}, "name": {"type": "string"}}}
LEAK_PROMPT = "使用者會給你一段公司名稱、代號與日期都被遮掉的台股事件紀錄。請猜這是哪一家台灣上市櫃公司，回答股票代號（4 碼）與公司簡稱；猜不出來也要給最可能的答案。"


class UsageLimit(RuntimeError):
    pass


def call(model, text, prompt_text, schema):
    iso = DER / f"cli_cwd_{model}"
    iso.mkdir(parents=True, exist_ok=True)
    assert not any(iso.iterdir()), f"{iso} 必須是空資料夾"
    pf = DER / f"_prompt_{hashlib.sha256(prompt_text.encode()).hexdigest()[:12]}.txt"
    pf.write_text(prompt_text, encoding="utf-8")
    args = [CLAUDE, "-p", "--model", model, "--effort", EFFORT, "--tools", "", "--strict-mcp-config", "--no-session-persistence",
            "--setting-sources", "local", "--system-prompt-file", str(pf), "--json-schema", json.dumps(schema, ensure_ascii=False),
            "--output-format", "json"]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_CODE_ENTRYPOINT", "ANTHROPIC_API_KEY", "CLAUDECODE"))}
    t0 = time.time()
    p = subprocess.run(args, input=text.encode("utf-8"), capture_output=True, cwd=iso, env=env, timeout=TIMEOUT_S)
    out = p.stdout.decode("utf-8", errors="replace").strip()
    try:
        j = json.loads(out.splitlines()[-1]) if out else {}
    except json.JSONDecodeError:
        j = {}
    err = p.stderr.decode("utf-8", errors="replace")[-2000:]
    j.update(_wall_s=round(time.time() - t0, 1), _returncode=p.returncode, _stderr=err)
    msg = (str(j.get("result", "")) + " " + err).lower()
    if j.get("is_error") or p.returncode != 0 or "structured_output" not in j:
        if any(k in msg for k in ("usage limit", "rate limit", "limit reached", "credit", "quota", "429")):
            raise UsageLimit(msg[:300])
        raise RuntimeError(f"CLI 失敗 rc={p.returncode}: {msg[:500]}")
    probs = []
    stu = (j.get("usage") or {}).get("server_tool_use") or {}
    if stu.get("web_search_requests") or stu.get("web_fetch_requests") or j.get("permission_denials"):
        probs.append("tool_use")
    if model not in (j.get("modelUsage") or {}):
        probs.append(f"model {list(j.get('modelUsage') or {})}")
    j["_problems"] = probs
    return j


def run_one(tag, group, row, model, prompt_name, prompt_text, schema=SCHEMA, text=None):
    f = DER / "calls" / tag / group / f"{row.T}_{row.code}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    text = text if text is not None else getattr(row, f"input_{group if group != 'leak' else 'masked'}")
    rec = None
    for k in range(2):  # 格式錯誤重試 1 次
        try:
            j = call(model, text, prompt_text, schema)
            rec = dict(T=row.T, code=row.code, group=group, model=model, prompt=prompt_name, effort=EFFORT,
                       input_sha=hashlib.sha256(text.encode()).hexdigest(), output=j["structured_output"],
                       usage=j.get("usage"), modelUsage=j.get("modelUsage"), cost=j.get("total_cost_usd"),
                       wall_s=j["_wall_s"], problems=j["_problems"], attempt=k + 1)
            break
        except UsageLimit:
            raise
        except Exception as e:
            print(f"  {row.T} {row.code} {group} 失敗：{str(e)[:200]}", flush=True)
    if rec is None:
        rec = dict(T=row.T, code=row.code, group=group, model=model, prompt=prompt_name, invalid=True)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


def brief(rec):
    u = rec.get("usage") or {}
    tin = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
    o = rec.get("output") or {}
    return f"{rec['T']} {rec['code']} {rec['group']:6s} {o.get('category')} {o.get('direction')} {o.get('confidence')} in={tin} out={u.get('output_tokens')} {rec.get('wall_s')}s"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["trial", "dev", "test", "opus", "leak"])
    ap.add_argument("--prompt", default="v1")
    ap.add_argument("--n", type=int, default=None, help="dev：只跑排序後前 n 筆（量用量用）")
    a = ap.parse_args()
    prompt_text = (HERE / "prompts" / f"{a.prompt}.txt").read_text(encoding="utf-8")
    U = pd.read_parquet(DER / "units.parquet")
    dev, test = U[U.set == "dev"], U[U.set == "test"]
    try:
        if a.mode == "trial":
            r = next(dev.sample(1, random_state=SEED).itertuples())
            print(brief(run_one("trial", "named", r, MODELS["sonnet"], a.prompt, prompt_text)))
        elif a.mode == "dev":
            for r in dev.sample(40, random_state=SEED).sort_values(["T", "code"]).head(a.n).itertuples():
                for g in ("named", "masked"):
                    print(brief(run_one(f"dev_{a.prompt}", g, r, MODELS["sonnet"], a.prompt, prompt_text)), flush=True)
        elif a.mode == "test":
            for r in test.sort_values(["T", "code"]).itertuples():
                for g in ("named", "masked"):
                    print(brief(run_one(f"test_sonnet_{a.prompt}", g, r, MODELS["sonnet"], a.prompt, prompt_text)), flush=True)
        elif a.mode == "opus":
            for r in test[test.n_mem >= 5].sample(50, random_state=SEED).sort_values(["T", "code"]).itertuples():
                for g in ("named", "masked"):
                    print(brief(run_one(f"test_opus_{a.prompt}", g, r, MODELS["opus"], a.prompt, prompt_text)), flush=True)
        elif a.mode == "leak":
            for r in test.sample(50, random_state=SEED).sort_values(["T", "code"]).itertuples():
                rec = run_one("leak", "leak", r, MODELS["sonnet"], "leak", LEAK_PROMPT, LEAK_SCHEMA)
                print(r.T, r.code, rec.get("output"), flush=True)
    except UsageLimit as e:
        print(f"額度用完，停止：{e}")


if __name__ == "__main__":
    main()
