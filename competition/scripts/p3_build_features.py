"""
Phase 3 模型交接檔 (取代 V3 13_export.py 的 features_*.csv.gz; RM-31..34)。分四類輸出, 互不混合:
  outputs/p3/handoff/predictors_YYYY.parquet  : date, code, 全部候選因子原始值 (未經全期篩選; allowlist = 漏斗候選 names)
                                                 只含當時時點正確池列 (2018-08-01 起; 之前列標 warmup 不輸出)
  outputs/p3/handoff/labels.parquet           : date, code, horizon, label (d+1 均價 → d+1+h 均價, 調整價),
                                                 label_start_date, label_end_date, label_available_at (end 日 14:30 +08:00 之後)
  outputs/p3/handoff/deployment_metadata.csv  : code, in_official150 (2026 部署限制; 不得進歷史訓練)
  outputs/p3/handoff/diagnostics.json         : 欄位清單、覆蓋率、allowlist hash、與舊特徵檔的差異說明
並以 feature_contract.check_predictor_columns 驗收 predictors 欄位。
"""
import os, sys, json, hashlib, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.engine.data import load_panel, membership, V3R, UNIV
from src.research.feature_contract import check_predictor_columns, FORMAL_START
OUT = os.path.join(RV, "outputs", "p3", "handoff"); os.makedirs(OUT, exist_ok=True)
cwd = os.getcwd(); os.chdir(V3R); sys.path.insert(0, V3R)
from common import load_factors
K = pd.read_pickle("funnel_cache.pkl"); names = list(K["names"])
F = load_factors(); os.chdir(cwd)
P = load_panel(); dates, codes = P["close"].index, list(P["close"].columns)
mem = membership(P, "pit") & (P["listed"].cumsum() >= 120)
mem = mem.loc[mem.index >= FORMAL_START]
allow = sorted(names)
check_predictor_columns(allow, allow)
stack = {n: F[n].reindex(index=mem.index, columns=codes).astype("float32").where(mem).stack() for n in allow}
X = pd.DataFrame(stack); X.index.names = ["date", "code"]
mk = mem.stack(); mk = mk[mk].index                                  # pandas 3 stack 不丟 NaN → 明確只留時點池列
X = X.reindex(mk).reset_index()
check_predictor_columns(X.columns, allow)
for y, g in X.groupby(X.date.dt.year):
    g.to_parquet(os.path.join(OUT, f"predictors_{y}.parquet"), index=False)
AV = P["avwap"]; idx = pd.Series(np.arange(len(dates)), index=dates)
rows = []
for h in (1, 5, 10, 20):
    lab = (AV.shift(-1 - h) / AV.shift(-1) - 1).reindex(index=mem.index).where(mem).stack().rename("label")
    lab = lab.reindex(mk).reset_index()
    lab.columns = ["date", "code", "label"]
    k = idx.reindex(lab.date).to_numpy()
    s = np.clip(k + 1, 0, len(dates) - 1); e = k + 1 + h
    lab["horizon"] = h
    lab["label_start_date"] = dates[s]
    lab["label_end_date"] = pd.Series([dates[x] if x < len(dates) else pd.NaT for x in e]).to_numpy()
    lab["label_available_at"] = (pd.to_datetime(lab.label_end_date) + pd.Timedelta(hours=14, minutes=30)).dt.tz_localize("Asia/Taipei")
    lab.loc[lab.label.isna(), "label_available_at"] = pd.NaT
    rows.append(lab)
L = pd.concat(rows, ignore_index=True); L.to_parquet(os.path.join(OUT, "labels.parquet"), index=False)
off = set(pd.read_csv(os.path.join(UNIV, "official_universe_2026.csv"), dtype={"ticker": str}, encoding="utf-8-sig").ticker)
pd.DataFrame({"code": codes, "in_official150": [c in off for c in codes]}).to_csv(os.path.join(OUT, "deployment_metadata.csv"), index=False)
end24 = L[(L.date <= "2024-12-31") & (L.label_end_date > pd.Timestamp("2024-12-31"))].groupby("horizon").size().to_dict()
diag = dict(n_predictors=len(allow), allowlist_sha256=hashlib.sha256("\n".join(allow).encode()).hexdigest(), rows=len(X),
            first_date=str(X.date.min().date()), last_date=str(X.date.max().date()),
            coverage=X[allow].notna().mean().round(3).to_dict(),
            immature_at_2024_end=end24,
            removed_vs_v3_features=["SCORE_MAIN", "SCORE_PRIOR", "in_official150 (改至 deployment_metadata)", "label_fwd* (改至 labels, 含可得時間)",
                                    "全期篩選後的欄位子集 (改為全部候選; 選欄須在折內進行)", "2018-01..07 列 (只作暖機)"],
            note="labels 為調整後成交均價報酬; label_available_at 取 end 日 14:30 (均價於收盤後公布)")
json.dump(diag, open(os.path.join(OUT, "diagnostics.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print({k: v for k, v in diag.items() if k != "coverage"})
