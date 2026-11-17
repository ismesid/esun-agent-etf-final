r"""04 步驟 4：呼叫 Claude CLI（本地訂閱額度）。每筆一個新對話、不開任何工具、空資料夾 cwd。

用法：
  python step4_call.py trial                 # 1 筆試呼叫（開發集，不遮名），量 token
  python step4_call.py dev  --prompt v1      # 開發集抽 40 筆 × 兩組
  python step4_call.py test --prompt vN --budget 30000000 --wait   # 測試集全部，依日期、每筆兩組一起（中斷可接續）
  python step4_call.py opus --prompt vN      # 測試集記憶 ≥5 則抽 50 筆 × 兩組，Opus
  python step4_call.py leak --prompt vN      # 遮名輸入抽 50 筆，請 Sonnet 猜公司
結果：data/derived/progress_report_2/04/calls/<tag>/<group>/<T>_<code>.json；已存在就跳過。
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DER = ROOT / "data/derived/progress_report_2/04"
_VSC = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".vscode/extensions/anthropic.claude-code-2.1.325-win32-x64/resources/native-binary/claude.exe"
# CLI 位置：環境變數 CLAUDE_BIN ＞ 本機 VS Code 擴充（Linda 的電腦）＞ PATH 上的 claude
CLAUDE = os.environ.get("CLAUDE_BIN") or (str(_VSC) if _VSC.exists() else (shutil.which("claude") or "claude"))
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
# 證交所／櫃買「產業別」代碼（公司基本資料）→ 名稱
IND_NAME = {"01": "水泥工業", "02": "食品工業", "03": "塑膠工業", "04": "紡織纖維", "05": "電機機械", "06": "電器電纜",
            "08": "玻璃陶瓷", "09": "造紙工業", "10": "鋼鐵工業", "11": "橡膠工業", "12": "汽車工業", "14": "建材營造",
            "15": "航運業", "16": "觀光餐旅", "17": "金融保險業", "18": "貿易百貨", "19": "綜合", "20": "其他",
            "21": "化學工業", "22": "生技醫療業", "23": "油電燃氣業", "24": "半導體業", "25": "電腦及週邊設備業",
            "26": "光電業", "27": "通信網路業", "28": "電子零組件業", "29": "電子通路業", "30": "資訊服務業",
            "31": "其他電子業", "32": "文化創意業", "33": "農業科技業", "34": "電子商務", "35": "綠能環保",
            "36": "數位雲端", "37": "運動休閒", "38": "居家生活"}


def industries():
    """150 檔的產業別名稱（洩漏檢查的答案與固定清單）。"""
    import step3_inputs as S3
    out = {}
    for r in json.load(open(S3.STATIC / "twse_company.json", encoding="utf-8")):
        out[r["公司代號"]] = r["產業別"]
    for r in json.load(open(S3.STATIC / "tpex_company.json", encoding="utf-8")):
        out[r["SecuritiesCompanyCode"]] = r["SecuritiesIndustryCode"]
    return {k: IND_NAME[v] for k, v in out.items() if v in IND_NAME}


INDUSTRY_LIST = sorted(set(IND_NAME.values()))
LEAK_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["code", "name", "industry"],
               "properties": {"code": {"type": "string"}, "name": {"type": "string"},
                              "industry": {"type": "string", "enum": INDUSTRY_LIST}}}
LEAK_PROMPT = "使用者會給你一段公司名稱、代號與日期都被遮掉的台股事件紀錄。請猜這是哪一家台灣上市櫃公司，回答股票代號（4 碼）與公司簡稱；猜不出來也要給最可能的答案。另外從固定清單選出這家公司的產業別（證交所／櫃買分類）：" + "、".join(INDUSTRY_LIST) + "。"


LEAK_COL = "masked"  # --mask v2 時改成 masked_v2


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
    env["DISABLE_PROMPT_CACHING"] = "1"  # 每筆輸入都不同、快取用不到；1 小時快取寫入計價 2 倍，關掉以省額度（不影響輸出）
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
        if any(k in msg for k in ("usage limit", "rate limit", "limit reached", "credit", "quota", "429",
                                  "5-hour limit", "weekly limit", "hit your", "limit · resets")):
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
    text = text if text is not None else getattr(row, f"input_{group if group != 'leak' else LEAK_COL}")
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


def tokens_in(rec):
    u = rec.get("usage") or {}
    return (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)


class Budget(RuntimeError):
    pass


class Runner:
    """token 預算（只算這次新呼叫的輸入）；5 小時額度用完時每 20 分鐘重試一次，最多等 max_wait_h 小時。"""

    def __init__(self, budget, wait, max_wait_h=6, until=None):
        self.budget, self.wait, self.max_wait = budget, wait, max_wait_h * 3600
        self.until = until  # time.time() 秒數；到了就停（README「停止規則」）
        self.used = self.n = 0

    def __call__(self, tag, group, row, model, pname, ptext, schema=SCHEMA):
        if self.budget and self.used >= self.budget:
            raise Budget(f"已用 {self.used:,} token ≥ 預算 {self.budget:,}")
        if self.until and time.time() >= self.until:
            raise Budget("到達停止時間")
        cached = (DER / "calls" / tag / group / f"{row.T}_{row.code}.json").exists()
        waited = 0
        while True:
            try:
                rec = run_one(tag, group, row, model, pname, ptext, schema)
                break
            except UsageLimit as e:
                if not self.wait or waited >= self.max_wait:
                    raise
                if self.until and time.time() + 1200 >= self.until:
                    raise Budget("額度用完且等不到停止時間")
                print(f"[{time.strftime('%m-%d %H:%M')}] 額度用完，20 分鐘後重試（已等 {waited // 60} 分）：{str(e)[:120]}", flush=True)
                time.sleep(1200)
                waited += 1200
        if not cached:
            self.used += tokens_in(rec)
            self.n += 1
        return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["trial", "dev", "test", "opus", "leak", "order", "queue"])
    ap.add_argument("--prompt", default="v1")
    ap.add_argument("--n", type=int, default=None, help="dev：只跑排序後前 n 筆（量用量用）")
    ap.add_argument("--budget", type=int, default=None, help="這次新呼叫的輸入 token 上限，到了就停（每週額度用）")
    ap.add_argument("--wait", action="store_true", help="5 小時額度用完時等待重試，而不是停止")
    ap.add_argument("--group", choices=["named", "masked", "masked_v2"], help="queue：只跑這一組")
    ap.add_argument("--mask", choices=["v1", "v2"], default="v1", help="遮名版本；v2＝11/18 洩漏檢查失敗後的加強版（units_masked_v2.parquet）")
    ap.add_argument("--start", type=int, default=0, help="queue：固定順序的起點（0 起算，含）")
    ap.add_argument("--end", type=int, default=None, help="queue：終點（不含）")
    ap.add_argument("--until", default=None, help="停止時間，例如 '2026-11-19 03:00'（本機時間）")
    a = ap.parse_args()
    prompt_text = (HERE / "prompts" / f"{a.prompt}.txt").read_text(encoding="utf-8")
    U = pd.read_parquet(DER / "units.parquet")
    if a.mask == "v2" or a.group == "masked_v2":  # 遮名換成 v2；不遮名輸入不變
        V = pd.read_parquet(DER / "units_masked_v2.parquet").set_index(["T", "code"])
        U["input_masked_v2"] = [V.at[(t, c), "input_masked"] for t, c in zip(U["T"], U["code"])]
    MG = "masked_v2" if a.mask == "v2" else "masked"
    global LEAK_COL
    LEAK_COL = MG
    dev, test = U[U.set == "dev"], U[U.set == "test"]
    until = time.mktime(time.strptime(a.until, "%Y-%m-%d %H:%M")) if a.until else None
    run = Runner(a.budget, a.wait, until=until)
    ORDER = HERE / "test_order.csv"

    def pairs(rows, tag, model):
        for r in rows.itertuples():
            for g in ("named", MG):  # 每筆兩組一起，中途停下兩組筆數相同
                print(brief(run(tag, g, r, model, a.prompt, prompt_text)), flush=True)

    try:
        if a.mode == "trial":
            r = next(dev.sample(1, random_state=SEED).itertuples())
            print(brief(run("trial", "named", r, MODELS["sonnet"], a.prompt, prompt_text)))
        elif a.mode == "dev":
            pairs(dev.sample(40, random_state=SEED).sort_values(["T", "code"]).head(a.n), f"dev_{a.prompt}", MODELS["sonnet"])
        elif a.mode == "order":
            # 測試集固定隨機順序（README「執行順序與停止規則」）；開跑前 commit
            o = test.sort_values(["T", "code"]).sample(frac=1, random_state=SEED)[["T", "code"]].reset_index(drop=True)
            o.index.name = "pos"
            o.to_csv(ORDER, encoding="utf-8")
            print(f"寫入 {ORDER.name}：{len(o)} 筆")
        elif a.mode == "queue":
            o = pd.read_csv(ORDER, dtype=str)
            keys = set(zip(test["T"].astype(str), test["code"].astype(str)))
            if set(zip(o["T"], o["code"])) != keys:
                sys.exit("test_order.csv 與目前測試集單位不一致：先重跑 order 並 commit")
            idx = test.set_index(["T", "code"])
            seg = o.iloc[a.start:a.end]
            print(f"queue {a.group} 第 {a.start}～{(a.end or len(o)) - 1} 筆，共 {len(seg)} 筆", flush=True)
            for k, (T, code) in enumerate(zip(seg["T"], seg["code"]), start=a.start):
                r = next(idx.loc[[(T, code)]].reset_index().itertuples())
                print(f"#{k} " + brief(run(f"test_sonnet_{a.prompt}", a.group, r, MODELS["sonnet"], a.prompt, prompt_text)), flush=True)
        elif a.mode == "test":
            pairs(test.sort_values(["T", "code"]), f"test_sonnet_{a.prompt}", MODELS["sonnet"])
        elif a.mode == "opus":
            pairs(test[test.n_mem >= 5].sample(50, random_state=SEED).sort_values(["T", "code"]), f"test_opus_{a.prompt}", MODELS["opus"])
        elif a.mode == "leak":
            # 依股票分層：有單位的股票隨機排序取前 50 檔，每檔隨機 1 筆（README「洩漏檢查（修訂）」）
            sd = SEED + 1 if a.mask == "v2" else SEED  # v2 重檢另抽 50 筆，避免對著同一批樣本調遮名
            stocks = pd.Series(sorted(test.code.unique())).sample(frac=1, random_state=sd).head(50)
            pick = pd.concat([test[test.code == c].sample(1, random_state=sd) for c in stocks])
            for r in pick.sort_values(["T", "code"]).itertuples():
                rec = run("leak_v3" if a.mask == "v2" else "leak_v2", "leak", r, MODELS["sonnet"], "leak_" + hashlib.sha256(LEAK_PROMPT.encode("utf-8")).hexdigest()[:12], LEAK_PROMPT, LEAK_SCHEMA)
                print(r.T, r.code, rec.get("output"), flush=True)
    except (UsageLimit, Budget) as e:  # noqa
        print(f"停止：{e}")
    print(f"這次新呼叫 {run.n} 次、輸入 {run.used:,} token", flush=True)


if __name__ == "__main__":
    main()
