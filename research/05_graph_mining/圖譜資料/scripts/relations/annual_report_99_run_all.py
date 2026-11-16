"""Rebuild every output of relations/annual_report/ from the cached extraction files, in dependency order.

  s18_rows.csv   <- annual_report_30_s18.py        (raw/annual_report_rel/llm/s18/*.tsv)
  affiliates.csv <- annual_report_20_affiliates.py (rule extraction + raw/annual_report_rel/llm/aff/*.tsv)
  edges.csv      <- annual_report_60_edges.py      (s18_rows.csv + llm/rp/*.tsv + llm/ct/*.tsv; marks verify_sample rows spot)
  edge_flags.csv <- annual_report_50_edge_flags.py (needs the new edges.csv and affiliates.csv)
  coverage.csv   <- annual_report_70_coverage.py

Not re-run here: 00_pages / 10_locate (PDF text cache and section location; slow, only when the PDFs change) and the
LLM extraction steps (15_batches -> sub-agents -> llm/*.tsv), and 80_verify (sampling / scoring).
Run: python -u annual_report_99_run_all.py
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDER = ["30_s18", "20_affiliates", "60_edges", "50_edge_flags", "70_coverage"]

for step in ORDER:
    print(f"##### annual_report_{step}.py", flush=True)
    subprocess.run([sys.executable, "-X", "utf8", "-u", str(HERE / f"annual_report_{step}.py")], check=True)
