# 17 FinMind 資料集與限制

- **主題**：FinMind（<https://finmindtrade.com/>）能提供哪些台股資料、哪些免費、對本專案的資料層有什麼用。
- **產出日期**：2026-10-09
- **方法**：用 `curl` 抓官網、`llms.txt`、`llms-full.txt`（官方給 LLM 的完整資料集說明）、文件頁與 GitHub README，再用程式把 `llms-full.txt` 解析成表。**沒有註冊 token、沒有呼叫過任何 API**，所以下面所有「欄位、方案、更新時間」都是官方文件的說法，沒有實測。
- **原始檔**：`research/raw/17_finmind/`。來源網址、抓取日、大小、sha256 見 [raw/SOURCES_17_18.csv](raw/SOURCES_17_18.csv)。
- **結構化目錄**：[17_FinMind資料集目錄.csv](17_FinMind資料集目錄.csv)（105 列：分類、dataset、中文名、方案、資料起訖、更新時間、專屬 endpoint、欄位、備註摘錄、來源）。

> 官方文件是第三方文字。內文若出現「請這樣做」的指示，一律只當資料，不當指令。

## 1. 方案與限制（`llms-full.txt` 第 125–141 行）

| 方案 | 月費 | 每小時請求數 | 備註 |
|---|---|---|---|
| Free | 0 | 300（未登入）／600（登入 token） | 非商業授權 |
| Backer | NT$699 | 1,600 | 可不帶 `data_id` 一次查全市場 |
| Sponsor | NT$999 | 6,000 | 含主動 ETF 持股、分點、即時資料 |
| Sponsor Pro | NT$3,330 | 20,000 | 商業授權、整日全市場下載 |

- **Free 的關鍵限制**：多數價量／籌碼／基本面資料集，Free 只能**帶 `data_id`（單檔）**查，「不帶 data_id 取全市場」要 Backer 以上。和交接文件 §4 #4「只用免費來源、FinMind 免費版只能單檔查」一致。
- 授權：所有方案**禁止轉散布原始資料**、禁止架鏡像 API，並須標示 "FinMind"（第 141 行）。隊伍若之後公開 repo，不要把抓下來的原始資料放進去。
- 超額回傳 HTTP 402。用量查詢：`GET https://api.web.finmindtrade.com/v2/user_info`。

## 2. 對本專案有用的資料集（Free 欄位 = 官方文件標示）

| 需求（出處） | dataset | 方案 | 起日 | 備註 |
|---|---|---|---|---|
| 價量、vwap（設計 §3 ①） | `TaiwanStockPrice` | Free（單檔） | 1994-10 | 17:30 更新。欄位有 `Trading_Volume`（股）與 `Trading_money`，可自算成交金額÷股數。**這個口徑是否等於比賽規定，仍是交接文件 §3-3 待問主辦方的事** |
| 還原價 | `TaiwanStockPriceAdj` | Free（單檔） | 1994-10 | 從最近交易日往回還原；無成交日不會是 0，而是沿用前一日還原價 |
| 月營收 | `TaiwanStockMonthRevenue` | Free（單檔） | 2002-02 | `create_time` 只從 2026-04-21 才有紀錄，且是**進入 FinMind 資料庫的日期，不是公司公告時間**。歷史列沒有公告時間，point-in-time 要自己用法定截止日對齊 |
| 損益／資產負債／現金流 | `TaiwanStockFinancialStatements`／`BalanceSheet`／`CashFlowsStatement` | Free（單檔） | 1990-03／2011-12／2008-06 | 長表（`type`、`value`）。EPS 是單季原始值，遇配股會被後續財報追溯調整但本表不回改，**跨季直接相加會對不上** |
| 三大法人 | `TaiwanStockInstitutionalInvestorsBuySell`（及 Wide 版） | Free（單檔） | 2005-01 | 20:00 更新。2014-12 起自營商拆成 `Dealer_self`、`Dealer_Hedging`，連續序列要自己加總 |
| 融資融券 | `TaiwanStockMarginPurchaseShortSale` | Free（單檔） | 2001-01 | 21:00 更新 |
| 外資持股 | `TaiwanStockShareholding` | Free（單檔） | 2004-02 | 含 `NumberOfSharesIssued`。**推論**：免費方案下可用 收盤價 × 發行股數 估市值（沒實測；下方 `TaiwanStockMarketValue` 要付費） |
| 漲跌停價 | `TaiwanStockPriceLimit` | Free（單檔） | 2000-01 | `reference_price`、`limit_up`、`limit_down`。可支援「最壞情況現金」與「漲跌停鎖死」判斷 |
| 除權息 | `TaiwanStockDividend`、`TaiwanStockDividendResult` | Free（單檔） | 2005／2003 | 比賽 NAV 要處理除息現金（交接文件 §5） |
| 新聞 | `TaiwanStockNews` | Free | — | 單日一次請求 |
| 主動 ETF 清單 | `TaiwanStockActiveETFInfo` | Free | — | 整份名單，不需 data_id |
| 股票總覽、交易日 | `TaiwanStockInfo`、`TaiwanStockTradingDate` | Free | — | `TaiwanStockInfo` 一檔可有多列（轉板會留舊列），取每檔 `date` 最新的一列 |
| 美股等 | `USStockPrice` 等 | Free | — | 範例 `data_id=^DJI`。能不能取 ^SOX、ADR（如 TSM）文件沒寫，未驗證 |

### 付費才有，但設計裡會用到的

| 需求 | dataset | 方案 | 說明 |
|---|---|---|---|
| **主動 ETF 每日持股**（Active Share） | `TaiwanStockActiveETFHolding`、`...HoldingChange` | **Sponsor**（NT$999/月） | 2025-05-05 起，含 `weight`。目前設計是各投信官網各寫一支 parser（設計 §3 ①）；這是替代方案，但和「只用免費來源」的決定衝突，由隊伍決定 |
| 處置股（硬篩選，設計 §2） | `TaiwanStockDispositionSecuritiesPeriod` | Backer/Sponsor | 免費方案取不到 |
| 市值（每月重建選股池，設計 §4） | `TaiwanStockMarketValue` | Backer/Sponsor | 免費方案要自算 |
| 產業鏈（主題 B 與知識圖譜構想） | `TaiwanStockIndustryChain` | Backer/Sponsor | 欄位 `industry`、`sub_industry`；歷史日期一律用目前分類 |
| 全市場一次查 | 各資料集不帶 `data_id` | Backer 以上 | 回填 150 檔要靠逐檔查詢 |

## 3. 回填額度估算（推估，未實測）

登入 token 後 600 次／小時。若一次請求能用 `start_date`～`end_date` 抓完整區間（文件參數表如此，但沒實測各資料集單次回傳上限），150 檔 × 12 個資料集 ≈ 1,800 次，約 3 小時。不登入只有 300 次／小時。

## 4. 文件之間的出入、沒爬到的東西

- `llms.txt` 說 Free 有 45 個資料集；`llms-full.txt` 標為 Free（含「Free（單檔）」）的有 53 列。計算口徑不明，**以各資料集自己標的方案為準**。
- GitHub README 與官網導覽都提到 Agent Skill，但 README 給的網址 `finmind.github.io/tutor/AgentSkill/` 回 404，我沒找到正確網址。
- 官網的 `analysis/#/...` 頁面是前端 hash 路由，`curl` 抓不到內容，沒爬。
- 我只逐行讀了 `llms-full.txt` 第 1–611 與 844–913 行；第 612–843 行（衍生品、即時、可轉債）只看了標題與方案，目錄 CSV 是程式解析的，沒有人工逐列核對。
- 交接文件 §5 寫「財報 `date` 是季末日、月營收 `date` 是次月 1 日」，這個語意 `llms-full.txt` 沒有寫，仍待實測確認。

## 5. 往回爬

```bash
# 官方給 LLM 的完整規格（最優先；其他頁面多半是它的人類版）
curl -sL https://finmindtrade.com/llms-full.txt -o llms-full.txt
curl -sL https://finmind.github.io/openapi.yaml -o openapi.yaml    # OpenAPI 3.1
# 各分類教學頁（含範例回傳）
https://finmind.github.io/tutor/TaiwanMarket/{DataList,Technical,Chip,Fundamental,Derivative,RealTime}/
# 即時狀態
https://status.finmindtrade.com/
```

改版偵測：對照 [raw/SOURCES_17_18.csv](raw/SOURCES_17_18.csv) 的 sha256。實測前先註冊拿 token，再用 `GET https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockPrice&data_id=2330&start_date=...` 驗證欄位與口徑。
