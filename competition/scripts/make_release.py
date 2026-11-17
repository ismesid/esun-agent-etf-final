"""
Phase 7 凍結: 打包當前程式與設定 → releases/<code_version>.zip, 寫 RELEASE_MANIFEST.json (凍結參數、雜湊、驗收摘要、回滾)。
code_version 與 D-Plan agent_metadata.code_version 相同 (src/ + configs/ 內容雜湊), 晉級審查時可對應到這個 zip。
"""
import glob, hashlib, json, os, subprocess, sys, zipfile, datetime as dt
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.live import daily as D, factors as FX
from src.events import config as EC
cv = D.code_version(); tz = dt.timezone(dt.timedelta(hours=8)); ec = EC.load()
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
files = sorted(set(glob.glob(os.path.join(RV, "src", "**", "*.py"), recursive=True) + glob.glob(os.path.join(RV, "configs", "*")) +
                   glob.glob(os.path.join(RV, "scripts", "*.py")) + glob.glob(os.path.join(RV, "tests", "*.py")) +
                   glob.glob(os.path.join(RV, "tests", "event_cases", "*.json")) + glob.glob(os.path.join(RV, "tests", "fixtures", "*.jsonl")) + [os.path.join(RV, f) for f in ("run_pipeline.py", "README.md")] + glob.glob(os.path.join(RV, "evidence", "official_1018", "*.json"))))
os.makedirs(os.path.join(RV, "releases"), exist_ok=True)
zp = os.path.join(RV, "releases", f"{cv.replace(':', '_')}.zip")
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
    for f in files: z.write(f, os.path.relpath(f, RV))
pt = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"], cwd=RV, capture_output=True, text=True,
                    env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"))
last = [l for l in pt.stdout.splitlines() if "passed" in l or "failed" in l][-1:]
load = lambda p: json.load(open(os.path.join(RV, p), encoding="utf-8")) if os.path.exists(os.path.join(RV, p)) else None
M = dict(release_id=cv, created_at=dt.datetime.now(tz).isoformat(timespec="seconds"), team_id=D.TEAM,
         frozen=dict(strategy="F4 (DY, F_HOLD, REV_YOY_Z, CNTD60), 方向全 +1", weights=FX.frozen_weights(), weights_source="outputs/p3/fold_manifest.csv fold 2025-26_viewed (訓練 ≤2024-12-02 |IC5|, 4 位小數)",
                     engine=str(D.CFG), as_official=D.AS_OFFICIAL, as_buffer=D.AS_BUFFER, fill_policy="no_vwap_no_fill (DataPack §2.3)",
                     dividend_mode="official (應收配息/配股)", universe="官方 150 檔 ∩ 上市滿 120 交易日 ∩ 決策日未停牌",
                     dy_rule="TEJ 每股股利錨定 2026-10-14 ÷ 官方收盤 (TWSE 殖利率只作監控)", revenue_rule="TEJ 逐家發布日 (≤10/14) + 官方 OpenAPI 月營收每日快照 (可用日 = max(次月 11 日, 首次出現日))",
                     event_overlay={k: ec[k] for k in ("version", "default_mode", "allow_enabled", "model", "layer_A", "layer_B", "restrictions", "candidate_top_k", "limits")},
                     tej_end=str(FX.TEJ_END.date()), update_rule="賽中不重選因子、不改權重; 只修阻斷錯誤 (每次變更換 code_version 並重跑測試)",
                     degradation="單一因子來源缺 → 該因子不計分 (DEGRADED); 上市股發行股數缺 → 沿用前一官方日 / TEJ; 分數覆蓋 <50% → 不換股只修合規; 收盤缺 → BLOCKED_PRICES; 可選池 <70% → BLOCKED_POOL; DataPack 缺結算 → BLOCKED_DATAPACK; 資料包收盤 ≠ 行情 → BLOCKED_SELFCHECK; AS<15% → BLOCKED_AS; ETF 快照沿用至 45 日 (MoneyDJ 停用)"),
         release_zip=os.path.relpath(zp, RV), release_zip_sha256=sha(zp), files={os.path.relpath(f, RV).replace("\\", "/"): sha(f) for f in files},
         preregistration_sha256=open(os.path.join(RV, "outputs", "p5", "PREREG_SHA256.txt")).read().split()[0],
         tests=last[0] if last else pt.stdout[-200:], parity=load("outputs/p6/parity_summary.json"), replay=load("outputs/p7/replay_summary.json"),
         rollback=["保留舊 release zip; 回滾 = 解壓上一個 releases/<id>.zip 覆蓋 src/ configs/ scripts/ 後重跑 tests",
                   "或在使用者的 git repo: git checkout <上一個 release commit>", "回滾後 code_version 自動回到舊值 (內容雜湊)"])
json.dump(M, open(os.path.join(RV, "RELEASE_MANIFEST.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print(cv, M["tests"], os.path.relpath(zp, RV))
