# system/ — 整合系統空殼

> 2026-10-15。把 Joyce、Linda、Grace、彭博資料與圖探勘串成一套每日系統的**空殼**：契約、流程、驗證都是真的，會跑、有測試；排名與配置是**佔位**，等隊友接上。
> 設計依據與各組現況見 [TZZ/research/30_隊友資料與系統整合盤點.md](../TZZ/research/30_隊友資料與系統整合盤點.md)。官方規格以 v4.3 為準（[docs/official/](docs/official/)）。

## 流程

```
DataPack JSON（後台下載）──► PortfolioState、前日 NAV
價格簿 closes.parquet ─────► 前一交易日官方收盤
特徵集 features/<name>/ ───► 決策日面板（ticker × 特徵）
        │
   Ranker.score ──► 分數
        │
   build_context ──► 凍結的證據（sources、observations）寫入 runs/<日期>/frozen/
        │
   Allocator.decide ──► 目標權重 + 市場判斷 + 理由
        │
   derive_orders（官方公式，機械推導）──► assemble_dplan（v4.3）──► DPlanValidator
        │
   runs/<日期>/D-Plan_<隊伍>_<日期>.json（僅在驗證未 INVALID 時寫出）＋ manifest.json（全部輸入輸出的 sha256）
```

## 目錄

| 檔案 | 作用 | 狀態 |
|---|---|---|
| `fundsys/accounting.py` | Decimal 記帳邊界、`PortfolioState`、官方限制與費率 | 真實（改寫自 Joyce 的 `competition/models.py`、`policy.py`） |
| `fundsys/orders.py` | 官方下單推導 `floor(w × 前日淨值 ÷ 前日收盤 ÷ 1000)`、現金估算 | 真實（改寫自 Joyce 的 `orders.py`） |
| `fundsys/inputs.py` | 讀 DataPack（含 `null` ≠ 空倉、NAV 對帳）、價格簿、universe | 真實 |
| `fundsys/features.py` | **特徵集契約**的載入與檢查、決策日面板 | 真實 |
| `fundsys/context.py` | 證據建構（sources、observations） | **佔位**：URL 是 `shell.invalid` |
| `fundsys/ranking.py` | `Ranker` 介面＋手設權重 z-score | **佔位** |
| `fundsys/allocation.py` | `Allocator` 介面＋前 N 名等權 | **佔位** |
| `fundsys/dplan.py` | D-Plan v4.3 組裝、`exact_json` 輸出 | 真實（改寫自 Joyce 的 `dplan/generator.py`） |
| `fundsys/validate.py` | v4.3 schema＋語意檢查（引用鏈、訂單推導、現金、姿態、持股數…） | 真實（改寫自 Joyce 的 `dplan/validation.py`，見下） |
| `fundsys/pipeline.py` | 串起整條流程、寫 manifest | 真實 |
| `config/availability_rules.yaml` | 可用日規則表（特徵集必須指名其中一條） | 真實；標 `proposed` 的規則隊伍未確認 |
| `config/universe.csv` | 150 檔（與 Joyce 的相同，sha256 一致） | 真實 |

## 怎麼跑

在 `system/` 底下（Python 用 `C:\Users\E2546\AppData\Local\Python\bin\python.exe`，本機 `python` 是 Store 捷徑）：

```
python -m pytest -q -p no:cacheprovider          # 38 項；不要加 -I（pytest 的相依套件在使用者 site-packages）
python -m fundsys.cli run --trade-date 2026-10-27 --team-id TEAM_042 \
    --datapack data/datapack/2026-10-27.json --features data/features --closes data/closes.parquet \
    --rank-feature <特徵集>.<特徵>=1.0
```

`data/`、`runs/`、`.env` 都被 `.gitignore` 擋掉。測試用的 DataPack、價格簿、特徵集都是合成的（`tests/conftest.py`），不是市場資料。

## 插入點：誰接什麼

| 要接的東西 | 接在哪 | 要交的格式 |
|---|---|---|
| **官方前日收盤** | `--closes` | parquet，index＝交易日（`DatetimeIndex` 遞增），columns＝4 碼 ticker，float64。圖探勘的快取（2008–2016-06、2022–2024）或 Joyce 的資料層都可產出 |
| **特徵集**（圖探勘、Grace 的文字訊號、彭博衍生、Joyce 的營收／法人因子…） | `--features <目錄>/<名稱>/` | `features.parquet`：index `(date, ticker)`、特徵欄 float64、`NaN`＝沒有值；`metadata.json`：`name`（＝目錄名）、`version`、`rule`（須在規則表內）、`status`（`production`／`draft`／`fixture`）、`features`（＝欄位清單）。`date` 是**決策日 T**：該列只用 T 日截止前依規則可用的資料 |
| **排名模型**（因子漏斗、LightGBM） | `fundsys/ranking.py` 的 `Ranker` | `score(panel) -> Series`，越高越好，無法評分的給 `NaN`（會被排除，不補 0） |
| **配置**（LLM 或程式最佳化） | `fundsys/allocation.py` 的 `Allocator.decide(ctx)` | 回傳 `AllocationDecision`：每個現有持股都要出現在 `targets`（0＝出清）、市場判斷、每檔理由。**股數與訂單一律由程式推導，配置器沒有寫股數的介面** |
| **真實證據來源** | `fundsys/context.py` 的 `build_context` | 換成真實 provenance：官方網址、`content_as_of`、新聞的 `archive_url`、真實數值的 observations |
| **事後評估隔離**（Linda 的做法） | 未建 | 只讀 `runs/<日期>/`（已凍結的輸出），不得被決策流程讀到 |
| **DataPack** | `--datapack` | 後台「文件繳交」頁手動下載的 JSON；程式不自動下載 |

## 與 Joyce MVP 的差別（改寫時刻意改的）

- **沒有「資料截止時間限制執行完成時間」**：Joyce 的 `C6_CUTOFF` 把 `data_cutoff` 當成 `run_completed_at` 的上限（`workflow.py:163`、`validation.py:144-145`），資料截止在 Agent 執行前就凍結，依程式路徑 live 會失敗（子代理讀碼，我確認了呼叫路徑，沒有實跑）。這裡完成時間只對照主辦方收件時間（有給才查），`data_cutoff` 只限制來源自己的時間戳（不得有未來時間的證據）。測試：`test_run_completion_is_not_bounded_by_data_cutoff`。
- **v4.3**：`schema_version` 填 `4.3`，驗證用 v4.3 schema；帳戶狀態讀 DataPack 而不是自己記帳。
- **sources 上限**：Joyce 每檔每資料集各加一筆 source（子代理估算會超過 50）。這裡一個資料集一筆 source，所有觀察共用。
- **沒有 `strict`／`UNVERIFIED` 的層層閘門**：缺少結算輸入時回報 `UNVERIFIED`；證據是否真實由 manifest 的 `not_submittable_reasons` 明說，而不是用旗標組合推論。

## 從 Linda 借的

- manifest：每次執行記錄全部輸入與輸出的 sha256；凍結的 `frozen/context.json` 在配置器執行**之前**寫出並記錄 hash。
- `submit_ready` 永遠是 `false`，並列出原因（佔位來源、佔位排名、佔位配置器、非 production 的特徵集）。**這個空殼不會把任何一次執行標成可提交。**

## 還沒做（空殼刻意不做）

- 沒有 LLM 呼叫、沒有金鑰讀取。第一個會讀金鑰的是 LLM 配置器。
- 沒有資料抓取、沒有交易日曆（`trading_days` 參數留著給驗證器，管線尚未傳入）。
- 沒有 Active Share、主動 ETF 持股（Joyce 的 `portfolio/active_share.py` 與 `benchmark.py` 還沒移植）。
- 沒有排程、沒有提交、沒有回測。
- 費稅取整、Active Share 口徑、提交時窗等官方規則缺口，見 research/30 §3 與交接文件 §3。

## 金鑰放哪

複製 `.env.example` 成 `system/.env`，Claude 金鑰填 `ANTHROPIC_API_KEY=`（Anthropic SDK 讀的標準變數名）。`.env` 已被 git 忽略。**不要貼進對話或 commit。**

隊友的元件用的是別家金鑰，變數名各自不同：Joyce 的 Gemini 程式讀 `joyce's mvp/research_agent/.env` 的 `GOOGLE_API_KEY`；Grace 的 `batch_classify.py` 讀 `GEMINI_API_KEY`（沒設就互動輸入）。這些不是 `system/` 要用的。D-Plan 的 `agent_metadata.model_provider` 填 `anthropic` 是官方允許的值。
