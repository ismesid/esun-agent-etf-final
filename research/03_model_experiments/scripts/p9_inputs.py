"""
P9 S1: 補件 (唯讀複製, 不覆蓋)、輸入雜湊驗證 (R4)、三份因子清單、套件版本 → outputs/p9/inputs_manifest.json
計畫 §2、§3、§7 S1。任何雜湊不符 → 結束碼 1, 不得進入 S2。
"""
import csv, glob, json, os, shutil, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import pyarrow.parquet as pq
from src.research import p9_common as C

C.verify_plan()
REPRO, V3 = os.path.join(C.ROOT, C.REPRO_REL), os.path.join(C.ROOT, C.V3_REL)
SUPP = {C.REPRO_REL: ["factors.pkl", "factors_inst.pkl", "factors_prior.pkl", "factors_rev.pkl", "factor_meta.csv",
                      "factor_meta_inst.csv", "factor_meta_prior.csv", "factor_meta_rev.csv", "pit_universe.csv",
                      "official_universe_2026.csv", "lookahead_check.csv"],
        C.V3_REL: ["factors_bbg.pkl", "factors_in.pkl", "factor_meta_bbg.csv", "factor_meta_in.csv", "funnel_result.pkl"]}

# ---- 既有雜湊紀錄 (p0_inventory + manifest; 兩者都是原始位元組雜湊)
known = {}
def walk(o, src):
    if isinstance(o, dict):
        if "sha256" in o and "path" in o: known.setdefault(o["sha256"], []).append(f"{src}:{o['path']}")
        for v in o.values(): walk(v, src)
    elif isinstance(o, list):
        for v in o: walk(v, src)
walk(json.load(open(os.path.join(RV, "outputs", "p0_inventory.json"), encoding="utf-8")), "p0_inventory")
for p, h in json.load(open(os.path.join(RV, "manifest.json"), encoding="utf-8"))["files"].items():
    known.setdefault(h if isinstance(h, str) else h.get("sha256", ""), []).append(f"manifest:{p}")
for r in csv.DictReader(open(os.path.join(RV, "outputs", "p0_code_identity.csv"), encoding="utf-8-sig")):
    known.setdefault(r["repro"], []).append(f"p0_code_identity:{r['layer']}/{r['file']}")

rows, bad = [], []
def record(path, kind, source=None):
    raw, lf = C.sha256_raw(path), C.sha256_file(path)          # 工作樹可能被 autocrlf 改成 CRLF → 也比對 LF 版
    ok = raw in known or lf in known
    basis = "recorded" if ok else ("equals_source" if source and C.sha256_raw(source) == raw else "unrecorded")
    if basis == "unrecorded": bad.append(path)
    rows.append(dict(path=os.path.relpath(path, C.ROOT), kind=kind, bytes=os.path.getsize(path), sha256_raw=raw,
                     sha256_lf=lf, basis=basis, recorded_as=(known.get(raw) or known.get(lf) or [])[:2],
                     source=os.path.relpath(source, C.ROOT) if source else None))

# ---- 1) 補件: Yushan → examination (不覆蓋; 已存在則必須與來源相同)
for rel, names in SUPP.items():
    for n in names:
        src, dst = os.path.join(C.YUSHAN, rel, n), os.path.join(C.ROOT, rel, n)
        if not os.path.exists(src): bad.append(f"missing source {src}"); continue
        if not os.path.exists(dst):
            shutil.copy2(src, dst)
        elif C.sha256_raw(dst) != C.sha256_raw(src):
            bad.append(f"existing differs from source: {dst}"); continue
        record(dst, "supplement", src)

# ---- 2) 其他輸入
H = os.path.join(RV, "outputs", "p3", "handoff")
for p in sorted(glob.glob(os.path.join(H, "predictors_*.parquet"))) + [os.path.join(H, "labels.parquet")]:
    record(p, "handoff")
record(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"), "baseline_scores")
record(os.path.join(RV, "outputs", "p3", "fold_manifest.csv"), "baseline_folds")
record(os.path.join(RV, "outputs", "p5", "seasons.csv"), "phase5_seasons")
record(os.path.join(REPRO, "panel.pkl"), "engine")
for n in ["pit_universe.csv", "official_universe_2026.csv"]:
    record(os.path.join(C.ROOT, "factor_research", n), "engine")
record(os.path.join(V3, "funnel_cache.pkl"), "v3_cache")
for p in sorted(glob.glob(os.path.join(V3, "*.py")) + glob.glob(os.path.join(REPRO, "*.py"))):
    record(p, "v3_code")

# ---- 3) 因子清單 (§3)
cols = [c for c in pq.read_schema(os.path.join(H, "predictors_2024.parquet")).names if c not in ("date", "code")]
assert len(cols) == 271, len(cols)
for grp in (C.IN_, C.BBG, C.NEWS, C.TRUNC_DIFF, C.COMPOSITION):
    missing = [c for c in grp if c not in cols]; assert not missing, missing
tej = sorted(c for c in cols if c not in set(C.IN_ + C.BBG + C.NEWS))
m235 = sorted(c for c in tej if c not in C.TRUNC_DIFF)
nocs = sorted(c for c in m235 if c not in C.COMPOSITION)
assert (len(tej), len(m235), len(nocs)) == (237, 235, 219), (len(tej), len(m235), len(nocs))
lists = {}
for name, L in (("tej237", tej), ("model235", m235), ("nocs219", nocs)):
    p = os.path.join(RV, "configs", C.FEATURE_LISTS[name])
    open(p, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    lists[name] = dict(path=os.path.relpath(p, RV), n=len(L), sha256=C.sha256_file(p))

# ---- 4) 版本
import platform, numpy, pandas, pyarrow, lightgbm, sklearn, scipy
try:
    import arch; arch_v = arch.__version__
except Exception:
    arch_v = None
versions = dict(python=platform.python_version(), numpy=numpy.__version__, pandas=pandas.__version__,
                pyarrow=pyarrow.__version__, lightgbm=lightgbm.__version__, sklearn=sklearn.__version__,
                scipy=scipy.__version__, arch=arch_v)

seasons_lf = next(r["sha256_lf"] for r in rows if r["kind"] == "phase5_seasons")
C.write_json("inputs_manifest.json", dict(created_at=C.now_tw(), plan_sha256=C.verify_plan(), root=C.ROOT,
                                          versions=versions, feature_lists=lists, seasons_csv_sha256_lf=seasons_lf,
                                          files=rows, problems=bad))
ok = not bad
C.trial_log("S1", "PASS" if ok else "FAIL", reason="; ".join(bad)[:500])
print("files", len(rows), "| recorded", sum(r["basis"] == "recorded" for r in rows),
      "| equals_source", sum(r["basis"] == "equals_source" for r in rows),
      "| unrecorded", sum(r["basis"] == "unrecorded" for r in rows), "| problems", bad)
print("feature lists", {k: v["n"] for k, v in lists.items()}, "| versions", versions)
sys.exit(0 if ok else 1)
