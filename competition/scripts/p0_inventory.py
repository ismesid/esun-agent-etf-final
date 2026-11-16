"""
Phase 0: 版本盤點與 hash 清單 (唯讀)。
 - 原始研究 v3 程式 vs 審計重現副本程式: 逐檔 sha256 比對 (程式必須逐字相同, 資料輸出可不同)
 - 原始資料 (tej_export / bloomberg / extra110)、重現 pkl、規則原文、Agent 主要模組: sha256 + 大小 + mtime
 - 環境: python / pandas / numpy 版本
輸出: outputs/p0_inventory.json, outputs/p0_code_identity.csv ; 並寫 manifest.json 的 inputs 區塊
用法: python p0_inventory.py
"""
import hashlib, json, os, platform, sys, glob, datetime as dt
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); RV = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(RV, "..", ".."))            # esun-agent-fund
OUT = os.path.join(RV, "outputs")
V3_ORIG = os.path.join(ROOT, "factor_research", "inlcude_bloomberg", "v3_比賽回測")
REPRO = os.path.join(ROOT, "examination", "audit_inlcude_bloombreg", "repro", "factor_research")
V3_REPRO = os.path.join(REPRO, "inlcude_bloombreg", "v3_比賽回測")


def sha(p, n=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(n)
            if not b: break
            h.update(b)
    return h.hexdigest()


def rec(p):
    st = os.stat(p)
    return dict(path=os.path.relpath(p, ROOT), sha256=sha(p), bytes=st.st_size,
                mtime=dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"))


rows = []
for f in sorted(glob.glob(os.path.join(V3_ORIG, "*.py"))):
    g = os.path.join(V3_REPRO, os.path.basename(f))
    rows.append(dict(file=os.path.basename(f), layer="v3", orig=sha(f), repro=sha(g) if os.path.exists(g) else None))
for f in sorted(glob.glob(os.path.join(ROOT, "factor_research", "*.py"))):
    g = os.path.join(REPRO, os.path.basename(f))
    rows.append(dict(file=os.path.basename(f), layer="factor_research_root", orig=sha(f), repro=sha(g) if os.path.exists(g) else None))
C = pd.DataFrame(rows); C["identical"] = C.orig == C.repro
C.to_csv(os.path.join(OUT, "p0_code_identity.csv"), index=False)

groups = {
    "raw_tej": glob.glob(os.path.join(ROOT, "tej_export", "*")),
    "raw_bloomberg": glob.glob(os.path.join(ROOT, "bloomberg", "*.xlsx")) + glob.glob(os.path.join(ROOT, "bloomberg", "mkup", "*")),
    "raw_extra110": glob.glob(os.path.join(ROOT, "extra110", "*")),
    "universe_lists": [os.path.join(ROOT, "factor_research", x) for x in ("pit_universe.csv", "official_universe_2026.csv")],
    "repro_pkl": glob.glob(os.path.join(REPRO, "*.pkl")) + glob.glob(os.path.join(V3_REPRO, "*.pkl")),
    "rules_text": glob.glob(os.path.join(ROOT, "examination", "audit_inlcude_bloombreg", "evidence", "*.txt"))
                  + [os.path.join(ROOT, "examination", "audit_inlcude_bloombreg_2ndo", "evidence", "twse_holidaySchedule_115.json")],
    "agent_official_docs": glob.glob(os.path.join(ROOT, "esun-agent-fund", "docs", "official", "*")),
    "agent_config": glob.glob(os.path.join(ROOT, "esun-agent-fund", "config", "*")),
    "agent_engine_src": glob.glob(os.path.join(ROOT, "esun-agent-fund", "src", "competition", "*.py"))
                        + glob.glob(os.path.join(ROOT, "esun-agent-fund", "src", "portfolio", "*.py")),
    "second_opinion": glob.glob(os.path.join(ROOT, "examination", "second_opinion_20261017", "*")),
    "review_2ndo_scripts": glob.glob(os.path.join(ROOT, "examination", "audit_inlcude_bloombreg_2ndo", "scripts", "*.py")),
}
inv = {k: [rec(p) for p in sorted(v) if os.path.isfile(p)] for k, v in groups.items()}
env = dict(python=sys.version, platform=platform.platform(), numpy=np.__version__, pandas=pd.__version__,
           executable=sys.executable, run_at=dt.datetime.now().astimezone().isoformat(timespec="seconds"))
json.dump(dict(env=env, inputs=inv, code_identity_all_identical=bool(C.identical.all()),
               code_identity_mismatch=C[~C.identical].file.tolist()),
          open(os.path.join(OUT, "p0_inventory.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("code files", len(C), "identical", int(C.identical.sum()), "mismatch", C[~C.identical].file.tolist())
for k, v in inv.items():
    print(k, len(v))
print(env)
