"""05 步驟 2：每個交易日呼叫一次 Sonnet（CLI、關工具、關提示快取；帳號由 CLAUDE_CONFIG_DIR 決定）。
  python step2_call.py dev  [--until 'YYYY-MM-DD HH:MM']   # 開發集：只檢查格式
  python step2_call.py test [--until ...]                    # 測試集：提示詞凍結後
輸出：data/derived/progress_report_2/05/calls/<set>_v1/<T>.json
"""
import argparse
import hashlib
import importlib.util
import json
import time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_spec = importlib.util.spec_from_file_location("s4", HERE.parent / "04_event_expectation/step4_call.py")
S4 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(S4)
DER = ROOT / "data/derived/progress_report_2/05"
MODEL = "claude-sonnet-5-5"
DIRS = ["up", "down", "flat"]
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["direction_1d", "confidence_1d", "direction_3d", "confidence_3d", "drivers", "driver_category", "cash", "reason"],
          "properties": {"direction_1d": {"type": "string", "enum": DIRS}, "confidence_1d": {"type": "number", "minimum": 0, "maximum": 1},
                         "direction_3d": {"type": "string", "enum": DIRS}, "confidence_3d": {"type": "number", "minimum": 0, "maximum": 1},
                         "drivers": {"type": "array", "items": {"type": "integer"}},
                         "driver_category": {"type": "string", "enum": ["總體經濟", "政治選舉", "地緣衝突", "海外公司或人物", "產業與公司", "其他"]},
                         "cash": {"type": "string", "enum": ["維持", "12%", "24%"]},
                         "reason": {"type": "string"}}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("set", choices=["dev", "test"])
    ap.add_argument("--prompt", default="v1")
    ap.add_argument("--until", default=None)
    a = ap.parse_args()
    until = time.mktime(time.strptime(a.until, "%Y-%m-%d %H:%M")) if a.until else None
    ptext = (HERE / "prompts" / f"{a.prompt}.txt").read_text(encoding="utf-8")
    X = pd.read_parquet(DER / "inputs.parquet")
    X = X[X.set == a.set].sort_values("T")
    S4.DER = DER
    for r in X.itertuples():
        f = DER / "calls" / f"{a.set}_{a.prompt}" / f"{r.T}.json"
        if f.exists():
            continue
        rec = None
        for k in range(2):  # 格式錯誤重試 1 次
            j = None
            while True:
                if until and time.time() >= until:
                    print("到達停止時間"); return
                try:
                    j = S4.call(MODEL, r.input, ptext, SCHEMA)
                    break
                except S4.UsageLimit as e:
                    if until and time.time() + 1200 >= until:
                        print("額度用完且等不到停止時間"); return
                    print(f"[{time.strftime('%m-%d %H:%M')}] 額度用完，20 分鐘後重試：{str(e)[:100]}", flush=True)
                    time.sleep(1200)
                except Exception as e:  # noqa: BLE001
                    print(f"  {r.T} 失敗：{str(e)[:200]}", flush=True)
                    break
            if j and j.get("structured_output"):
                rec = dict(T=r.T, set=a.set, model=MODEL, prompt=a.prompt, prompt_sha=hashlib.sha256(ptext.encode()).hexdigest(),
                           input_sha=r.sha, output=j["structured_output"], usage=j.get("usage"), modelUsage=j.get("modelUsage"),
                           wall_s=j.get("_wall_s"), attempt=k + 1)
                break
        rec = rec or dict(T=r.T, set=a.set, invalid=True)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{r.T} {'無效' if rec.get('invalid') else 'ok'} {rec.get('wall_s')}s", flush=True)  # 不印方向


if __name__ == "__main__":
    main()
