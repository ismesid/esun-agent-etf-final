# 模型組交接（MODEL_TEAM_HANDOFF）

完整契約：`reports/FEATURE_CONTRACT.md`。本頁只寫怎麼用。

## 檔案（`outputs/p3/handoff/`，由 `scripts/p3_build_features.py` 產生；parquet 未進 git，重跑即可）

| 檔案 | 內容 |
|---|---|
| `predictors_YYYY.parquet` | `date, code` ＋ 271 個候選因子原始值。只含當時的時點正確池列，2018-08-01 起 |
| `labels.parquet` | `date, code, horizon(1/5/10/20), label, label_start_date, label_end_date, label_available_at` |
| `deployment_metadata.csv` | `code, in_official150`：只用於 2026 部署限制 |
| `diagnostics.json` | allowlist sha256、覆蓋率、未成熟標籤數 |

## 規則（違反任何一條，結果都不能稱為樣本外）

1. **只用 allowlist 欄位**：`check_predictor_columns` 會拒收 `SCORE*`、`*official*`、`label*`、`*fwd*` 等欄位。
2. **標籤要成熟**：訓練列必須 `label_available_at ≤ 訓練截止`（`training_rows`）。2024-12-31 時，h=20 有 3,150 列尚未成熟。
3. **選欄、方向、標準化、權重都在折內做**：用 expanding walk-forward，參考 `outputs/p3/fold_manifest.csv`。不要用全期挑出的子集。
4. **2025–26 已被看過多次**，只能當診斷，不能當測試集。
5. **產業分類（_IN 因子）是現況分類**，不是時點正確，只能作診斷。

## 載入範例

```python
import glob, pandas as pd, sys
sys.path.insert(0, r"C:\Users\User\esun-agent-fund\examination\remediation_v1")
from src.research.feature_contract import check_predictor_columns, training_rows, assert_training_frame
H = r"C:\Users\User\esun-agent-fund\examination\remediation_v1\outputs\p3\handoff"
X = pd.concat(pd.read_parquet(f) for f in sorted(glob.glob(H + r"\predictors_*.parquet")))
allow = [c for c in X.columns if c not in ("date", "code")]
check_predictor_columns(X.columns, allow)
L = pd.read_parquet(H + r"\labels.parquet")
y = training_rows(L, cutoff="2023-12-31", horizon=5)          # 只取在 2023-12-31 已成熟的 5 日標籤
train = X.merge(y[["date", "code", "label", "label_available_at"]], on=["date", "code"])
assert_training_frame(train, "2023-12-31", allow)                 # 欄位、日期、標籤成熟度全部檢查
```

## 與正式策略的關係

目前正式策略是固定的 F4 四因子（`reports/STRATEGY_DECISION.md`），賽中不重選。模型組的新模型若要進入正式策略，必須另開版本：先預註冊、用 walk-forward 驗證，並勝過 F4 與 λ=0 可交易基準。
