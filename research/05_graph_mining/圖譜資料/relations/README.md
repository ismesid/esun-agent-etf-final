# 多關係圖層（relations/）格式規格

> 2026-10-16 建立。使用者要求「無所不用其極建好這張圖」，目的是把 150 檔中沒有鄰居的 96 檔補上關係。
> 這一層**和現有的 `edges.csv`（年報原料段的供應鏈邊）並存，不取代它**。現有三張表與 `build_edges.py` 不動；資料格式.md 的 E2「同業、競爭者不建邊」只約束 `edges.csv`，這一層刻意收錄同業、集團等其他關係，用 `relation` 區分。

## 目錄

| 位置 | 放什麼 | 進 git |
|---|---|---|
| `relations/<來源>/edges.csv` | 該來源產生的關係邊（格式見下） | 是 |
| `relations/<來源>/README.md` | 怎麼建、資料可回溯到哪年、覆蓋、已知問題、用過哪些網域 | 是 |
| `scripts/relations/<來源>_*.py` | 可重跑的建置腳本 | 是 |
| `raw/<來源>/` | 下載的原始回應與中間檔（快取） | 否（`.gitignore` 已擋 `raw/`） |

`<來源>` 用英文小寫：`annual_report`、`group`、`text_peer`、`mops_material`、`overseas`、`open_data`、`inferred`。

## edges.csv 欄位（所有來源共用）

| 欄位 | 必填 | 說明 |
|---|---|---|
| `rel_id` | 是 | `<來源縮寫>_<6 位數>`，例如 `S18_000001`。同一來源內唯一 |
| `src`、`dst` | 否 | 解析到的 `node_id`（規則見下）；解析不到留空 |
| `src_raw`、`dst_raw` | 是 | 原文名稱，不改寫 |
| `relation` | 是 | 見下表；要新增種類就在本檔補一列 |
| `directed` | 是 | `Y`／`N`。無向關係一律 `src` &lt; `dst`（字串比較），避免重複 |
| `weight` | 否 | 數字；意義由 `weight_type` 決定 |
| `weight_type` | 否 | `share_of_supplier_sales`、`share_of_buyer_purchases`、`amount_twd`、`ownership_pct`、`cosine`、`io_coef`、`prob` |
| `confidence` | 是 | `A` 具名且有金額或比例；`B` 具名、文件明講關係；`C` 提及但關係或方向要推論；`D` 統計推估或相似度（非揭露） |
| `period` | 是 | 資料所屬期間，例如 `FY2023`、`2024-05`、`2024Q2` |
| `valid_from` | 是 | **公眾可取得的日期** `YYYY-MM-DD`。使用規則與 `edges.csv` 相同：決策日 t 只用 `valid_from < t`。查不到確切日期就取較晚的保守值，並在 `notes` 註明 |
| `valid_to` | 否 | 被下一期資料取代的日期；最新一期留空 |
| `source_type` | 是 | `annual_report_s18`、`related_party_note`、`affiliate_report`、`mops_material`、`mops_shareholding`、`10-K`、`20-F`、`supplier_list`、`io_table`、`patent`、`text_similarity`、`revenue_inference`、`other` |
| `source_ref` | 是 | 網址或本機路徑（`raw/` 下的相對路徑） |
| `source_page` | 否 | 頁碼、章節或紀錄編號 |
| `snippet` | 否 | 原文片段，揭露類必填，統計類可空 |
| `extracted_by` | 是 | `rule`、`llm:<模型名>`、`human` |
| `verified` | 是 | `none`、`spot`、`full` |
| `notes` | 否 | |

### relation 種類

| relation | 方向 | 意義 |
|---|---|---|
| `supplier_of` | 有向，src＝供應商、dst＝客戶 | 和 `edges.csv` 相同語意 |
| `owns` | 有向，src＝持股者、dst＝被持股者 | 持股，`weight` 為持股比例 |
| `same_group` | 無向 | 同一企業集團 |
| `related_party_trade` | 有向，src＝賣方、dst＝買方 | 關係人進銷貨；集團內交易，不等於外部需求 |
| `contract` | 有向，依合約性質 | 重大訊息中的具名合約、取得處分資產、資金貸與、背書保證；在 `notes` 寫細類 |
| `text_peer` | 無向 | 年報業務內容文字相似 |
| `tech_peer` | 無向 | 專利技術相似 |
| `io_link` | 有向，src＝上游產業的公司、dst＝下游 | 產業關聯表推得的產業層上下游 |
| `inferred_supplier` | 有向 | 統計推估的供應關係（連結預測），`confidence = D` |

## 節點解析

- 台灣上市櫃用股票代號，比對 `ref/name_dict.csv`（`name_short`、`name_full`、`name_en_short`）。
- 既有節點比對 `nodes.csv` 的 `node_id`、`name`、`aliases`。
- 解析不到就留空、保留原文；**新節點由整合步驟統一建立**，各來源不自行發 id，避免撞號。
- 不改 `nodes.csv`、`ref/` 下任何檔案。

## 規則

1. **時點**：每列的 `valid_from` 必須是公眾當時看得到的日期，不能用期末日或事後整理日。這是整個圖能不能拿來回測的前提。
2. **只建圖，不評估報酬**：這一層的建置與品質檢查不碰未來報酬標籤，不消耗 N_trials。拿報酬做 IC 檢定要另外事前登記。
3. **受保護、不可修改的檔案**：`edges.csv`、`nodes.csv`、`disclosures.csv`、`ref/` 全部、`scripts/` 既有腳本、`圖譜特徵/` 的程式。不要跑 `raw/step6/make_alias.py`，不要刪 `raw/nodedata/http/`。
4. **網路與條款**：
   - 禁用：`doc.twse.com.tw`、`mopsov.twse.com.tw`（robots.txt 全站禁止，等隊伍決定）；經濟日報（udn）、工商時報、MoneyDJ（robots.txt 擋 AI 爬蟲，MoneyDJ 明文禁止 AI 用途）。
   - 使用新網域前先讀它的 robots.txt 與使用條款，禁止就不用；用過的網域記在該來源的 README。
   - 間隔：MOPS 至少 3 秒；SEC 每秒不超過 5 次，User-Agent 用 `raw/sec_user_agent.txt`。回應快取到 `raw/<來源>/`，重跑不重抓。
   - 需要瀏覽器時只能用 `~/.claude/scripts/bh`（不要直接用 browser-harness），用完執行 `bh --stop`。
5. **LLM 抽取要可核對**：揭露類每列都要有 `snippet` 與 `source_page`；每個來源完成後抽至少 30 列，以獨立的第二次判讀核對，在 README 報告精確率與 Wilson 95% 信賴區間。
