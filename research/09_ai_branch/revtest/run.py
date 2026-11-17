r"""
月營收方向題：每個決定日呼叫一次 claude -p（隔離同組 B），存輸入、輸出、模型、雜湊；已完成的跳過。
  python -X utf8 revtest\run.py --tag sonnet
  python -X utf8 revtest\run.py --tag opus
runs\<tag>\<asof>\  input.txt  input_meta.json  cli.json  output.json  fixed.json  meta.json
不計算命中率（PREREG：10 月營收公布齊之後才由 evaluate.py 計算）。
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common as C  # noqa: E402
import run_cli as R  # noqa: E402
import build as B  # noqa: E402

RUNS = os.path.join(HERE, "runs")
REV_ASOF = "2026-11-06"          # 輸入用的營收全集（assemble 只取決定日以前公布的；與 10 月答案無關）


def day(tag: str, asof: str) -> dict:
    d = os.path.join(RUNS, tag, asof)
    fx = os.path.join(d, "fixed.json")
    if os.path.exists(fx):
        return C.jload(fx)
    os.makedirs(d, exist_ok=True)
    model = R.MODELS[tag]
    text, imeta = B.build(asof, REV_ASOF)
    with open(os.path.join(d, "input.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    C.jdump(imeta, os.path.join(d, "input_meta.json"))
    cj = C.jload(os.path.join(d, "cli.json"))
    if not (cj and cj.get("_input_sha256") == imeta["input_sha256"] and cj.get("_model") == model):
        cj = None
        for attempt in range(2):
            try:
                cj = R.call(model, text, B.PROMPT, B.SCHEMA); break
            except R.UsageLimit:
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
    probs = R.tool_check(cj, model)
    fixed = B.fix(out, B.news_lookup(text), C.codes150())
    fixed.update(asof=asof, target_month=imeta["target_month"], tool_problems=probs)
    meta = dict(tag=tag, model=model, effort=R.EFFORT, cli_version=subprocess.run([R.CLAUDE, "--version"], capture_output=True, text=True).stdout.strip(),
                prompt_sha256=C.sha256_file(B.PROMPT), schema_sha256=C.sha256_file(B.SCHEMA), prereg_sha256=C.sha256_file(os.path.join(HERE, "PREREG.md")),
                input_sha256=imeta["input_sha256"], output_sha256=C.sha256_text(json.dumps(out, ensure_ascii=False, sort_keys=True)),
                wall_s=cj.get("_wall_s"), usage=cj.get("usage"), modelUsage=cj.get("modelUsage"), num_turns=cj.get("num_turns"),
                tool_problems=probs, cli_args=R.cli_args(model, "<schema.json>", B.PROMPT)[1:])
    C.jdump(meta, os.path.join(d, "meta.json"))
    C.jdump(fixed, fx)
    return fixed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True, choices=list(R.MODELS))
    ap.add_argument("--only", default=None, help="只跑某個決定日")
    a = ap.parse_args()
    if not os.path.exists(B.SCHEMA):
        C.jdump(B.schema(), B.SCHEMA)
    for asof in ([a.only] if a.only else B.ASOFS):
        t0 = time.time()
        try:
            fx = day(a.tag, asof)
        except R.UsageLimit as e:
            print(f"額度用完，停在 {asof}：{e}", flush=True); return 3
        st = fx["stats"]
        n3 = sum(1 for v in fx["pred"].values() if v and v["conf"] == 3)
        print(f"{asof} {a.tag} {time.time() - t0:5.0f}s  conf3 {n3}（降級 {st['downgraded']}）  引用 {st['quotes_ok']}/{st['quotes']}"
              f"  缺 {st['missing']}" + (f"  工具問題 {fx['tool_problems']}" if fx["tool_problems"] else ""), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
