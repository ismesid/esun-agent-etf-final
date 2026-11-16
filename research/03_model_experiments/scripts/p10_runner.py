"""
P10 背景執行器 (同 v1: SetThreadExecutionState 防休眠、獨立行程、限制 BLAS 執行緒)。用法: python scripts/p10_runner.py S2 C1 ...
各指令輸出 outputs/p10/logs/<stage>_<nn>_<tag>.log; 狀態 outputs/p10/runner_<stage>.json。前一階段未全過就停止。
"""
import ctypes, os, subprocess, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.research import p10_common as PC

PY = sys.executable
STAGES = {
    "S2": dict(stop_on_fail=False, cmds=[
        ("pytest_r1", [PY, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider", "--ignore=tests/test_p9_audit.py", "--ignore=tests/test_p10_audit.py"]),
        ("r2", [PY, "scripts/p10_regression.py", "--part", "r2"]),
        ("r4", [PY, "scripts/p10_regression.py", "--part", "r4"]),
        ("r6", [PY, "scripts/p10_regression.py", "--part", "r6"]),
        ("r7", [PY, "scripts/p10_regression.py", "--part", "r7"]),
        ("summarize", [PY, "scripts/p10_regression.py", "--part", "summarize"]),
    ]),
    "C1": dict(stop_on_fail=True, cmds=[
        ("audit", [PY, "scripts/p10_c_run.py", "--mode", "audit"]),
        ("freeze", [PY, "scripts/p10_freeze_code.py", "--exp", "C"]),
        ("produce", [PY, "scripts/p10_c_run.py", "--mode", "produce"]),
        ("evaluate", [PY, "scripts/p10_evaluate.py", "--exp", "C", "--trial", "1"]),
        ("audit_post", [PY, "scripts/p10_audit_post.py", "--exp", "C", "--trial", "1"]),
    ]),
    "A1": dict(stop_on_fail=True, cmds=[
        ("audit", [PY, "scripts/p10_a_run.py", "--mode", "audit"]),
        ("freeze", [PY, "scripts/p10_freeze_code.py", "--exp", "A"]),
        ("produce", [PY, "scripts/p10_a_run.py", "--mode", "produce"]),
        ("evaluate", [PY, "scripts/p10_evaluate.py", "--exp", "A", "--trial", "1"]),
        ("audit_post", [PY, "scripts/p10_audit_post.py", "--exp", "A", "--trial", "1"]),
    ]),
}
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
try:
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
except Exception:
    pass
env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "PYTHONWARNINGS": "ignore",
       "OPENBLAS_NUM_THREADS": "2", "MKL_NUM_THREADS": "2", "OMP_NUM_THREADS": "2"}
logdir = os.path.join(PC.OUT, "logs"); os.makedirs(logdir, exist_ok=True)
try:
    for stage in sys.argv[1:]:
        spec = STAGES[stage]; sp = f"runner_{stage}.json"
        st = dict(stage=stage, state="running", started=PC.now_tw(), pid=os.getpid(), steps=[])
        try:
            for i, (tag, cmd) in enumerate(spec["cmds"], 1):
                t0 = time.time(); logp = os.path.join(logdir, f"{stage}_{i:02d}_{tag}.log")
                st["steps"].append(dict(tag=tag, state="running")); PC.write_json(sp, st)
                with open(logp, "w", encoding="utf-8") as f:
                    rc = subprocess.run(cmd, cwd=RV, stdout=f, stderr=subprocess.STDOUT, env=env).returncode
                st["steps"][-1].update(state="ok" if rc == 0 else "fail", rc=rc, seconds=round(time.time() - t0)); PC.write_json(sp, st)
                if rc != 0 and spec["stop_on_fail"]: break
            st["state"] = "done"
            st["all_ok"] = (st["steps"][-1]["state"] == "ok") if stage == "S2" else all(s["state"] == "ok" for s in st["steps"])   # S2 以彙整 (R1 允許 D1 的 4 項) 判定
        finally:
            st["finished"] = PC.now_tw()
            if st["state"] != "done": st["state"] = "crashed"
            PC.write_json(sp, st)
        if not st.get("all_ok"):
            break
finally:
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    except Exception:
        pass
