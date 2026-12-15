"""實盤反事實共用路徑（只讀第一次交付；第二次交付當作沒有）。"""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
PACK = os.path.join(ROOT, "data", "competition_live", "esun-agent-fund_since20261015_20261117")
REM = os.path.join(PACK, "repo_資料探勘", "remediation_v1")
RUNS = os.path.join(REM, "runs")
RAW = os.path.join(REM, "data_live", "raw")
OUT = os.path.join(ROOT, "data", "derived", "final_report", "live_cf")
REFETCH = os.path.join(OUT, "raw_refetch")
BENCH = os.path.join(ROOT, "analysis", "progress_report_2", "01_performance", "outputs", "benchmarks_daily.csv")
SNAP = os.path.join(PACK, "extra", "platform_fetch_20261117", "platform_snapshot.json")
CODES_FILE = os.path.join(PACK, "repo_資料探勘", "TZZ", "隊友給的資料", "tej_export", "stock_codes_150.txt")
TEJ_EXPORT = os.path.join(PACK, "repo_資料探勘", "TZZ", "隊友給的資料", "tej_export")
