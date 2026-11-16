"""
remediation_v1 完整重跑入口 (依序; 每步失敗即停止)。用法: python run_pipeline.py [--from STEP] [--skip-slow]
環境: Anaconda Python 3.14 / numpy 2.4 / pandas 3.0 / pyarrow 23 / scipy / openpyxl / pytest
輸入 (唯讀): ../audit_inlcude_bloombreg/repro (V3 程式逐字副本 + 重建 pkl)、../../tej_export、../../factor_research 名單、Agent repo config
"""
import os, subprocess, sys, time
RV = os.path.dirname(os.path.abspath(__file__))
V3 = os.path.join(RV, "..", "audit_inlcude_bloombreg", "repro", "factor_research", "inlcude_bloombreg", "v3_比賽回測")
STEPS = [
    ("p0_inventory", ["scripts/p0_inventory.py"]),
    ("p0_baseline", ["scripts/p0_baseline.py"]),
    ("p0_t01", ["scripts/p0_t01_exante_tests_copy.py", V3]),
    ("p1_calendar", ["scripts/p1_calendar.py"]),
    ("p2_build_market", ["scripts/p2_build_market.py"]),          # 加 --reread 會重讀 TEJ xlsx (約 3 分鐘)
    ("tests", ["-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"]),
    ("p2_engine_validation", ["scripts/p2_engine_validation.py"]),
    ("p3_walkforward", ["scripts/p3_walkforward.py"]),
    ("p3_truncation_check", ["scripts/p3_truncation_check.py"]),
    ("p3_build_features", ["scripts/p3_build_features.py"]),
    ("p3_pit_cases", ["scripts/p3_pit_cases.py"]),
    ("p3_sue_audit", ["scripts/p3_sue_audit.py"]),
    ("p4_etf_snapshot", ["scripts/p4_etf_snapshot.py"]),          # 使用 evidence 中已保存的原始 HTML (不重新抓取)
    ("p4_as_daily", ["scripts/p4_as_daily.py"]),
    ("p5_run_experiments", ["scripts/p5_run_experiments.py"]),    # 會驗證預註冊雜湊
    ("p5_factor_report", ["scripts/p5_factor_report.py"]),
    # Phase 6–7 (需網路或 data_live/raw 快取)
    ("p6_fetch_history", ["scripts/p6_fetch_history.py", "2026-09-01", "2026-10-16"]),
    ("p6_parity", ["scripts/p6_parity.py"]),
    ("p7_replay", ["scripts/p7_replay.py"]),
    ("tests_final", ["-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"]),
    ("issue_register", ["scripts/issue_register.py"]),
    ("make_release", ["scripts/make_release.py"]),
    ("make_manifest", ["scripts/make_manifest.py"]),
]
if __name__ == "__main__":
    start = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else None
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    os.makedirs(os.path.join(RV, "outputs", "pipeline_logs"), exist_ok=True)
    go = start is None
    for name, args in STEPS:
        go = go or name == start
        if not go: continue
        t = time.time(); log = open(os.path.join(RV, "outputs", "pipeline_logs", f"{name}.log"), "w", encoding="utf-8")
        r = subprocess.run([sys.executable] + args, cwd=RV, env=env, stdout=log, stderr=subprocess.STDOUT)
        print(f"{name}: exit {r.returncode} ({time.time() - t:.0f}s)", flush=True)
        if r.returncode != 0: sys.exit(r.returncode)
