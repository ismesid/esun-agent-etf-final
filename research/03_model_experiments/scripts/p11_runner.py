"""
P11 背景執行器 (複製自 p10_runner) (同 v1: SetThreadExecutionState 防休眠、獨立行程、限制 BLAS 執行緒)。用法: python scripts/p10_runner.py S2 C1 ...
各指令輸出 outputs/p10/logs/<stage>_<nn>_<tag>.log; 狀態 outputs/p10/runner_<stage>.json。前一階段未全過就停止。
"""
import ctypes, json, os, subprocess, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.research import p10_common as PC

PY = sys.executable
STAGES = {
    "V3": dict(stop_on_fail=True, cmds=[
        ("regression", [PY, "scripts/p11_run.py", "--mode", "regression"]),
        ("audit", [PY, "scripts/p11_run.py", "--mode", "audit"]),
        ("freeze", [PY, "scripts/p11_run.py", "--mode", "freeze"]),
        ("evaluate", [PY, "scripts/p11_run.py", "--mode", "evaluate", "--trial", "1"]),
        ("post", [PY, "scripts/p11_run.py", "--mode", "post", "--trial", "1"]),
    ]),
    "V3b": dict(stop_on_fail=True, cmds=[                       # trial_1 因 A11 檢查器誤報作廢 (未開啟)
        ("freeze", [PY, "scripts/p11_run.py", "--mode", "freeze"]),
        ("evaluate", [PY, "scripts/p11_run.py", "--mode", "evaluate", "--trial", "2"]),
        ("post", [PY, "scripts/p11_run.py", "--mode", "post", "--trial", "2"]),
    ]),
}
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
try:
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
except Exception:
    pass
env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "PYTHONWARNINGS": "ignore",
       "OPENBLAS_NUM_THREADS": "2", "MKL_NUM_THREADS": "2", "OMP_NUM_THREADS": "2"}
OUT11 = os.path.join(RV, "outputs", "p11"); logdir = os.path.join(OUT11, "logs"); os.makedirs(logdir, exist_ok=True)
try:
    for stage in sys.argv[1:]:
        spec = STAGES[stage]; sp = f"runner_{stage}.json"
        st = dict(stage=stage, state="running", started=PC.now_tw(), pid=os.getpid(), steps=[])
        try:
            for i, (tag, cmd) in enumerate(spec["cmds"], 1):
                t0 = time.time(); logp = os.path.join(logdir, f"{stage}_{i:02d}_{tag}.log")
                st["steps"].append(dict(tag=tag, state="running")); json.dump(st, open(os.path.join(OUT11, sp), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                with open(logp, "w", encoding="utf-8") as f:
                    rc = subprocess.run(cmd, cwd=RV, stdout=f, stderr=subprocess.STDOUT, env=env).returncode
                st["steps"][-1].update(state="ok" if rc == 0 else "fail", rc=rc, seconds=round(time.time() - t0)); json.dump(st, open(os.path.join(OUT11, sp), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                if rc != 0 and spec["stop_on_fail"]: break
            st["state"] = "done"
            st["all_ok"] = (st["steps"][-1]["state"] == "ok") if stage == "S2" else all(s["state"] == "ok" for s in st["steps"])   # S2 以彙整 (R1 允許 D1 的 4 項) 判定
        finally:
            st["finished"] = PC.now_tw()
            if st["state"] != "done": st["state"] = "crashed"
            json.dump(st, open(os.path.join(OUT11, sp), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if not st.get("all_ok"):
            break
finally:
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    except Exception:
        pass
