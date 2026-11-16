"""
P9 背景執行器: 執行期間以 SetThreadExecutionState 防止 Windows 休眠 (不改電源設定, 結束即恢復); 依序執行一個階段的指令。
用法: python scripts/p9_runner.py S2
每個指令的輸出寫到 outputs/p9/logs/<stage>_<nn>_<tag>.log; 狀態寫到 outputs/p9/runner_<stage>.json (完成時 state=done)。
註: 筆電闔蓋仍依系統設定休眠。
"""
import ctypes, json, os, subprocess, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.research import p9_common as PC

PY = sys.executable
STAGES = {
    "S2": dict(stop_on_fail=False, cmds=[
        ("inputs", [PY, "scripts/p9_inputs.py"]),
        ("pytest", [PY, "-m", "pytest", "tests", "-q", "-rs", "-p", "no:cacheprovider", "--ignore=tests/test_p9_audit.py"]),
        ("r2", [PY, "scripts/p9_regression.py", "--part", "r2"]),
        ("funnel_full", [PY, "scripts/p9_funnel_run.py", "--variant", "full"]),
        ("funnel_tej_pool", [PY, "scripts/p9_funnel_run.py", "--variant", "tej_pool"]),
        ("funnel_tej_subset", [PY, "scripts/p9_funnel_run.py", "--variant", "tej_subset"]),
        ("funnel_a101_check", [PY, "scripts/p9_funnel_run.py", "--variant", "tej_a101", "--check-only"]),
        ("summarize", [PY, "scripts/p9_regression.py", "--part", "summarize"]),
    ]),
    "S2b": dict(stop_on_fail=False, cmds=[                    # S2 第 1 次: pytest 未安裝、子集實作漏 IC/AC5 → 修正後重跑受影響項
        ("pytest", [PY, "-m", "pytest", "tests", "-q", "-rs", "-p", "no:cacheprovider", "--ignore=tests/test_p9_audit.py"]),
        ("funnel_tej_pool", [PY, "scripts/p9_funnel_run.py", "--variant", "tej_pool"]),
        ("funnel_tej_subset", [PY, "scripts/p9_funnel_run.py", "--variant", "tej_subset"]),
        ("summarize", [PY, "scripts/p9_regression.py", "--part", "summarize"]),
    ]),
    "S3": dict(stop_on_fail=True, cmds=[
        ("v3_base", [PY, "scripts/p9_audit_v3.py", "--mode", "base"]),
        ("v3_trunc2022", [PY, "scripts/p9_audit_v3.py", "--mode", "trunc2022"]),
        ("v3_trunc2024", [PY, "scripts/p9_audit_v3.py", "--mode", "trunc2024"]),
        ("audit_pre", [PY, "scripts/p9_audit_pre.py"]),
        ("audit_pytest", [PY, "-m", "pytest", "tests/test_p9_audit.py", "-q", "-p", "no:cacheprovider"]),
        ("freeze_code", [PY, "scripts/p9_freeze_code.py"]),
    ]),
    "S3r": dict(stop_on_fail=True, cmds=[                     # S3 重啟: V3_TEJ 三項已完成 (程式未改, 沿用 audit_v3_*.json)
        ("audit_pre", [PY, "scripts/p9_audit_pre.py"]),
        ("audit_pytest", [PY, "-m", "pytest", "tests/test_p9_audit.py", "-q", "-p", "no:cacheprovider"]),
        ("freeze_code", [PY, "scripts/p9_freeze_code.py"]),
    ]),
    "S3p": dict(stop_on_fail=True, cmds=[                     # 修正檢查器 (T1 自我比對、T7/T7+ IC 缺標籤) 後只重跑受影響項
        ("audit_pre_partial", [PY, "scripts/p9_audit_pre.py", "--partial"]),
        ("audit_pytest", [PY, "-m", "pytest", "tests/test_p9_audit.py", "-q", "-p", "no:cacheprovider"]),
        ("freeze_code", [PY, "scripts/p9_freeze_code.py"]),
    ]),
    "S4r": dict(stop_on_fail=True, cmds=[                     # trial_1 因 A13 誤報 (成本標籤 +0.3%) 作廢、永不開啟 → trial_2
        ("freeze_code", [PY, "scripts/p9_freeze_code.py"]),
        ("evaluate", [PY, "scripts/p9_evaluate.py", "--trial", "2"]),
        ("audit_post", [PY, "scripts/p9_audit_post.py", "--trial", "2"]),
    ]),
    "S4": dict(stop_on_fail=True, cmds=[                       # S4–S7 (trial 1)
        ("check_code", [PY, "scripts/p9_freeze_code.py", "--check"]),
        ("funnel_tej", [PY, "scripts/p9_funnel_run.py", "--variant", "tej"]),
        ("funnel_tej_a101", [PY, "scripts/p9_funnel_run.py", "--variant", "tej_a101"]),
        ("models", [PY, "scripts/p9_models_run.py"]),
        ("evaluate", [PY, "scripts/p9_evaluate.py", "--trial", "1"]),
        ("audit_post", [PY, "scripts/p9_audit_post.py", "--trial", "1"]),
    ]),
}

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
try:
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
except Exception:
    pass
env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "PYTHONWARNINGS": "ignore",   # 警告不進 log (A13)
       "OPENBLAS_NUM_THREADS": "2", "MKL_NUM_THREADS": "2", "OMP_NUM_THREADS": "2"}                  # 避免多行程超額訂閱; LightGBM 用參數 num_threads=8
logdir = os.path.join(PC.OUT, "logs"); os.makedirs(logdir, exist_ok=True)
try:
    for stage in sys.argv[1:]:                                    # 多個階段依序; 前一階段未全過就停止
        spec = STAGES[stage]; status_p = os.path.join(PC.OUT, f"runner_{stage}.json")
        status = dict(stage=stage, state="running", started=PC.now_tw(), pid=os.getpid(), steps=[])
        try:
            for i, (tag, cmd) in enumerate(spec["cmds"], 1):
                t0 = time.time(); logp = os.path.join(logdir, f"{stage}_{i:02d}_{tag}.log")
                status["steps"].append(dict(tag=tag, state="running", log=os.path.relpath(logp, RV)))
                PC.write_json(os.path.basename(status_p), status)
                with open(logp, "w", encoding="utf-8") as f:
                    rc = subprocess.run(cmd, cwd=RV, stdout=f, stderr=subprocess.STDOUT, env=env).returncode
                status["steps"][-1].update(state="ok" if rc == 0 else "fail", rc=rc, seconds=round(time.time() - t0))
                PC.write_json(os.path.basename(status_p), status)
                if rc != 0 and spec["stop_on_fail"]:
                    break
            status["state"] = "done"; status["all_ok"] = all(s_["state"] == "ok" for s_ in status["steps"])
        finally:
            status["finished"] = PC.now_tw()
            if status["state"] != "done": status["state"] = "crashed"
            PC.write_json(os.path.basename(status_p), status)
        if not status.get("all_ok"):
            break
finally:
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    except Exception:
        pass
