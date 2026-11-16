# relations/overseas：海外反向揭露與公開供應商名單

> 2026-10-16 建立（Claude Opus 主導，大量閱讀由 Sonnet 子 agent 平行做）。格式遵守 [../README.md](../README.md)。
> 目的：讓比賽 150 檔（`nodes.csv` 的 `graph_tier=T0`）在 2013–2024 有「有股價的鄰居」，補現有 `edges.csv` 只從 2023-04 起、只有 54 檔有鄰居的缺口。
> 只建圖，不碰報酬、不算 IC。

## 1. 產出

| 檔案 | 內容 | 進 git |
|---|---|---|
| `edges.csv` | **3,845 列** `supplier_of`（src＝供應商、dst＝客戶） | 是 |
| `name_table.csv` | 台灣公司英文名稱表（可擴充，見 §2.1） | 是 |
| `list_editions.csv`、`list_owners.csv` | 各家供應商名單的版本、網址、發布日依據 | 是 |
| `coverage_by_year.csv`、`coverage_t0.csv` | 覆蓋報告（§4） | 是 |
| `../../scripts/relations/overseas_edgar.py` | SEC 全文搜尋、下載、切句、分單位、分批 | 是 |
| `../../scripts/relations/overseas_lists.py` | 名單下載（robots 檢查）、轉文字、去重候選行、展開、Lenovo 欄位解析 | 是 |
| `../../scripts/relations/overseas_build.py` | 組 `edges.csv`、`valid_to`、節點解析、覆蓋報告 | 是 |
| `../../scripts/relations/overseas_verify.py` | 精確率抽樣與計分 | 是 |
| `../../raw/overseas/` | 快取、LLM 分類結果（含不建邊的類別）、名單原檔、抽樣與判讀 | 否 |

各來源列數（`valid_from` 範圍）：

| 來源 | 列數 | 台灣端已解析 | 兩端都解析 | `valid_from` | 證據 |
|---|---|---|---|---|---|
| SEC 10-K（含附件 EX-10/EX-13） | 1,825 | 1,786 | 825 | 2012-02 – 2024-12 | A 71、B 1,609、C 145 |
| SEC 20-F（含附件 EX-4） | 493 | 490 | 265 | 2012-03 – 2024-05 | A 8、B 401、C 84 |
| SEC 其他（S-1/F-1/10-Q/S-4/F-4/424B4，補查） | 24 | 22 | 3 | 2012-02 – 2022-12 | A 1、B 18、C 5 |
| Apple Supplier List（12 版） | 518 | 459 | 459 | 2012-01 – 2024-04 | B |
| Dell（13 版） | 461 | 406 | 0 | 2012-01 – 2025-01 | B |
| HP Inc.（9 版） | 260 | 236 | 0 | 2013-05 – 2025-08 | B |
| Lenovo（4 版） | 157 | 143 | 0 | 2021-01 – 2026-03 | B |
| Cisco（5 版） | 55 | 55 | 0 | 2021-05 – 2026-08 | B |
| Microsoft（1 版） | 30 | 29 | 0 | 2025-04 | B |
| Samsung Electronics（4 版） | 22 | 20 | 20 | 2019-04 – 2024-06 | B |

- `valid_from ≤ 2024-12-31` 的有 3,630 列；2025 年以後的列只供 F 與實賽。
- 「兩端都解析」為 0 的名單，是因為 Dell、HP、Lenovo、Cisco、Microsoft 不在 `nodes.csv`（只有 Apple、Samsung 在）。名單發布公司的代號寫在 `notes` 的 `owner ticker=`，等整合步驟建節點（§8）。
- 有占比的 80 列都是「台灣公司占申報公司營收」（`share_of_supplier_sales`），`weight` 單位是百分比（0–100）。

## 2. 做法

### 2.1 名稱表 `name_table.csv`

- 238 列、179 個代號：比賽 150 檔中 148 檔（7734 印能、7828 創新服務英文全名未查證，未列；0 命中者照列）＋ `nodes.csv` 32 個 T1 台灣上市櫃中的 31 個（8390 金益鼎英文名未查證）。
- 欄位：`code, phrase, kind（name/old_name/group/subsidiary/short/disambig）, search, note`。`search=Y` 拿去 EFTS 查；`R` 只在已下載的文件裡比對（太泛，例如 `ASUS` 在 EFTS 有 7,737 筆多為 American States Utility Services）；`N` 只用來消歧義（Wistron NeWeb、Foxconn Technology、Taiwan Semiconductor Co. 等）。
- 含舊名：Advanced Semiconductor Engineering、Siliconware、Chimei Innolux、Chi Mei Optoelectronics、AU Optronics、China Development Financial、Shin Kong Financial、Coretronic 等。
- 擴充：在本檔加列後重跑 §6 的指令即可（快取不重抓）。

### 2.2 SEC EDGAR 全文搜尋（efts.sec.gov）

1. **搜尋**：每個 `search=Y` 片語查 10-K、20-F（含修正版與其附件），申報日 **2012-01-01～2024-12-31**（多抓 2012，讓 2013 年初就有當期年報可用）。命中 10,552 筆、4,950 份文件；排除資產證券化信託（SIC 6189）與 EX-33/34/35 後下載 4,547 份。
2. **補查**：做完一輪後仍沒有鄰居的 16 檔科技股（8069 3163 4991 6415 6274 3264 6669 4979 1519 1504 1590 8299 2451 6548 2383 5289）再查 S-1、F-1、10-Q、S-4、F-4、424B4，+246 份。金融股命中多半是放款銀行，沒有補查。
3. **切句**：每份文件裡**所有**名稱（不只命中那家）所在的句子＋前後文 → 46,165 筆提及。
4. **分單位**：同一申報公司、同一台灣公司、句子去掉數字後相同 → 一個單位（每年照抄的句子只判一次），共 16,084 個。規則先排除：申報公司就是該台灣公司（自我提及）、子公司清單／同意書／認證等附件、句子沒有任何供需詞（6,519）、只有訴訟詞（644）、只有競爭詞（552）、短縮寫在全文找不到確認詞（684，例如 `SPIL` 在藥廠文件是 Sun Pharma）。剩 7,627 個候選。
5. **挑選**：每組（申報公司×台灣公司）用貪婪覆蓋，從最像供需的句子開始，挑到該組所有申報年度都被覆蓋為止；判成非供需的年度再補挑（第二輪）。共判讀 **3,289 個單位**（約占候選 43%）。
6. **分類**（Sonnet，指示見 `raw/overseas/edgar/classifier_instructions.md`）：supplier（供應商）、foundry（代工：晶圓代工、封測、EMS/ODM 組裝）、customer（客戶，含經銷商）、license（授權）、competitor、litigation、other（投資、放款、董事經歷、第三方關係、同名異物等）。結果：other 970、foundry 926、customer 523、competitor 476、supplier 155、litigation 134、license 105。全部分類（含不建邊的）在 `raw/overseas/edgar/classified_all.csv`。
7. **建邊**：只有 supplier、foundry、customer 建 `supplier_of`；台灣公司是 supplier／foundry 時 src＝台灣公司、dst＝申報公司，customer 反之。**假設（請確認）**：「代工」視為供應關係而建邊（TSMC→NVIDIA、鴻海→Apple 類），在 `notes` 的 `label=foundry` 可篩掉。分類器自己註明「間接（經由 ASIC 廠或代工廠）」「次階」「銷售代理」的不建邊（55 個單位）。
   - `confidence`：A＝有該台灣公司專屬的百分比；B＝具名且明講；C＝要推論（混合角色名單、合約已簽但在驗證階段等）。
   - `weight`：只放「該年度」的確切百分比。句子若同時列多個年度與多個百分比、或那個百分比只出現在別年的措辭裡，就不放占比、降為 B（`notes` 有寫）；「超過 10%」這種門檻也不放。
   - `period`＝申報文件的會計年度（`FY2019`）；同一（申報公司、台灣公司、方向、會計年度）只留一列，原版優先於修正版（取最早申報日）。
   - `valid_from`＝**申報日**（filing date）。`valid_to`＝同一申報公司**下一份年報**（10-K、10-KT、20-F、40-F）的申報日，取自 `data.sec.gov` submissions；之後再也沒有年報（被併購、下市）就用申報日＋15 個月，`notes` 註明。
   - `snippet`＝該份文件裡的原句片段（≤400 字）；`source_ref`＝文件網址；`source_page`＝表單或附件類型與 accession。
8. **節點解析**
   - 台灣端：用名稱表的代號，再依印出的名稱消歧義：Wistron NeWeb→6285、Wistron ITS→4953、Foxconn Technology Co.→2354、Taiwan Semiconductor Co.→5425、Inventec Appliances（2018 年賣給立訊前→2356，之後留空）、SPIL 在 2018-04-30 合併前留空（當時是獨立上市的 2325）、ASE Inc. 2018 年前對到 3711 並註明當時代號 2311。分類器判定是另一家台灣公司時（例如文件只寫「Wistron」實為啟碁），以 `entity=` 指定。
   - 外國端：申報公司 CIK → SEC 現行代號 → `nodes.csv`（例 `NASDAQ:NVDA`）；台灣的 20-F 申報公司（TSMC、UMC、ASE…）沿用既有對照。找不到就留空，`notes` 寫 `cik=`、申報公司名、`ticker=`（現行代號，未在 nodes）或 `ticker_at_filing=`（只有當年代號）。

### 2.3 公開供應商名單

| 公司 | 版本（`period`） | 來源 | `valid_from` 依據 |
|---|---|---|---|
| Apple | FY2011、FY2012–FY2018、FY2020–FY2023（FY2019 沒發布：FY2018 版在官網留到 2021-05） | Wayback 存檔；FY2023 為現行 q4cdn 檔 | FY2011＝2012-01-13（TechCrunch 當天報導首次公布）、FY2013＝2014-02-13（Fortune）、FY2023＝2024-04-23（TrendForce）；其餘用 Wayback 第一次擷取日 |
| Dell | 2012–2016 網頁名單（每年一份擷取）、2021–2024 PDF、FY2024 PDF | Wayback | Wayback 第一次擷取日 |
| HP Inc. | 2013（2 版）、2017、2019、2021-12（3 份擷取）、2024-01（2 份擷取） | Wayback（官網同一個文件編號每年覆寫） | Wayback 第一次擷取日 |
| Lenovo | 2020-08、2024-02、2025-02、2026-02 | Wayback | 2021 版用擷取日；其餘用文件頁尾「Published <月>」的月底 |
| Cisco | FY2020、FY2021、FY2023、FY2024、FY2025（FY2022 無存檔） | Wayback | 擷取日 |
| Samsung Electronics | 2018-10、2021、2022、2024 | Wayback | 擷取日 |
| Microsoft | FY2024 Top 100 | Wayback | 擷取日（2025-04-06） |

- 查過但**沒有具名名單**：Google（只有彙總）、Sony、Intel、Meta、Tesla；Nintendo 有 production partner 說法但無具名名單，且 `nintendo.co.jp` 的 robots.txt 擋 ClaudeBot，沒有使用。Amazon 的品牌商品名單在 `sustainability.aboutamazon.com`（robots 允許），但 `amazon.com` 明確擋 Claude，且名單以服飾、食品為主，**這輪沒有收**（§8）。HPE 名單存在但 hpe.com 連不上、Wayback 只有檢視頁，沒有收。Nokia（2021–2025）有名單，這輪沒有做。
- 對應方式：Apple 每版由 Sonnet 讀全文；其他公司先把各版文字去重成「候選行」（`raw/overseas/lists/<公司>/unique_lines.tsv`），由 Sonnet 標出台灣公司，再展開回每一版。每列 `relation_to_listed` 記 self／subsidiary／group_member／unlisted_tw／delisted_tw；子公司或廠區對回上市母公司，原名與依據寫在 `notes` 的 `printed=`、`mapping_basis=`。低信心的對應一律不解析（src 留空、保留原名）。
- 同一版裡同一家台灣公司的多個名稱（例如 Foxconn 各廠）合成一列，原名全部列在 `printed=`。`valid_to`＝同公司下一版的 `valid_from`，最新一版留空。
- **Lenovo 的次階**：Lenovo 表格分「Supplier」與「Company / Manufactory」兩欄，台灣公司只出現在別家供應商（例如 Invensense→ASE、Qualcomm→TSMC）底下時是那家的代工廠，不是 Lenovo 的直接供應商。用 PDF 座標解析欄位（`overseas_lists.py tier`），這類 50 列不建邊。
- Sharp（2016-08 起由鴻海控股的日本上市公司）在 Apple 名單對到 2317（subsidiary），整合時若要另建節點，可依 `printed=` 拆出。

### 2.4 日本有価証券報告書（未做）

EDINET API v2 自 2024 年起需要 Subscription-Key（免費，但要以電子郵件註冊帳號）。依規則需要 key 就不做，留給使用者決定（§8）。「主な相手先別の販売実績」可補 TSMC 以外的台灣客戶（例如東京威力、Lasertec、Screen 的台灣客戶），但 TSMC 已有大量鄰居，預期對零邊股幫助有限。

## 3. `notes` 欄位說明

`key=value` 以分號分隔。SEC 列：`cik`、`filer`、`ticker=`／`ticker_at_filing=`／`no ticker`／`node via existing filer override`、`label`（supplier/foundry/customer）、`tw_search_code`、`printed`（台灣公司印出的名稱）、`unit`（可回 `raw/overseas/edgar/units.jsonl` 查原文與所有年度）、`file_type`、消歧義說明、`valid_to` 規則、占比處理、`classifier:`（分類器備註）。名單列：`owner`、`owner ticker`、`edition`、`printed`、`relation_to_listed`、`mapping_basis`、`valid_from_basis`。

## 4. 覆蓋（只算 150 檔，鄰居要在 `nodes.csv` 有股價來源或是台灣上市櫃代號）

「可解析」＝另一端已解析，或未解析但有現行美股代號（`ticker=`），整合步驟補節點後就有股價。

| 年 | 有股價鄰居（本層） | 可解析鄰居（本層） | 原零邊 83 檔中有股價鄰居 | 原零邊 83 檔中可解析 | 現有 `edges.csv` | 現有 ∪ 本層（有股價） | 現有 ∪ 本層（可解析） |
|---|---|---|---|---|---|---|---|
| 2013 | 42 | 53 | 15 | 19 | 0 | 42 | 53 |
| 2014 | 41 | 52 | 15 | 19 | 0 | 41 | 52 |
| 2015 | 41 | 53 | 13 | 18 | 0 | 41 | 53 |
| 2016 | 44 | 55 | 14 | 21 | 0 | 44 | 55 |
| 2017 | 46 | 53 | 15 | 19 | 0 | 46 | 53 |
| 2018 | 44 | 56 | 14 | 20 | 0 | 44 | 56 |
| 2019 | 43 | 56 | 14 | 21 | 0 | 43 | 56 |
| 2020 | 43 | 53 | 14 | 21 | 0 | 43 | 53 |
| 2021 | 44 | 56 | 14 | 22 | 0 | 44 | 56 |
| 2022 | 46 | 60 | 18 | 26 | 0 | 46 | 60 |
| 2023 | 46 | 60 | 17 | 25 | 53 | 77 | 86 |
| 2024 | 45 | 61 | 16 | 25 | 53 | 76 | 85 |

「某年有鄰居」＝該年任一天有一條生效的邊（`valid_from ≤ 12/31` 且 `valid_to` 空白或 `> 1/1`）。150 檔中 86 檔至少有一列已解析的邊。

**原零邊 83 檔**（由 `edges.csv` 與 `nodes.csv` 算出）：
- 補到有股價鄰居 **21 檔**（括號為最早年份）：2301 光寶科（2013）、2313 華通（2013）、2337 旺宏（2013）、2344 華邦電（2016）、2368 金像電（2013）、2408 南亞科（2013）、2449 京元電子（2013）、3008 大立光（2013）、3017 奇鋐（2013）、3105 穩懋（2018）、3324 雙鴻（2013）、3665 貿聯-KY（2022）、3702 大聯大（2013）、3718 中光電投控（2013，見 §7）、4938 和碩（2013）、4966 譜瑞-KY（2013）、5274 信驊（2022）、6139 亞翔（2016）、6770 力積電（2013）、7769 鴻勁（2022）、8046 南電（2013）。
- 只有「可解析」鄰居 **11 檔**（外國申報公司或名單公司不在 `nodes.csv`）：1402 遠東新、1504 東元、2412 中華電、2603 長榮、2609 陽明、2615 萬海、3045 台灣大、4904 遠傳、5871 中租-KY、6182 合晶、6789 采鈺。
- 有列但另一端無代號或只在 2025 年後：2618 長榮航、2881 富邦金、2891 中信金、3163 波若威、3264 欣銓、4979 華星光、4991 環宇-KY、5483 中美晶、6446 藥華藥、8069 元太（10 檔）。
- 完全沒有：41 檔，多為金融、航運以外的內需股與小型設備股。

**邊在 2025 年後才生效的 9 檔**，本層把歷史延伸到：

| 代號 | 有股價鄰居起 | 可解析鄰居起 | 列數 | 主要來源 |
|---|---|---|---|---|
| 2317 鴻海 | 2013 | 2013 | 285 | Apple、Dell、HP 名單＋大量 10-K（Foxconn 代工） |
| 2324 仁寶 | 2013 | 2013 | 53 | Dell、HP、Apple 名單＋10-K |
| 2345 智邦 | 2014 | 2013 | 28 | 10-K（Brocade 等）、Cisco 名單 |
| 2347 聯強 | 2020 | 2017 | 8 | 10-K（Airgain、onsemi 的經銷商） |
| 3036 文曄 | 2013 | 2013 | 28 | 10-K 經銷（多家美國晶片商） |
| 3037 欣興 | 2013 | 2013 | 49 | Apple 名單＋10-K／20-F（載板供應） |
| 3231 緯創 | 2013 | 2013 | 85 | Dell、HP、Apple 名單＋10-K |
| 3661 世芯-KY | — | — | 0 | EFTS 只有 3 筆，非供需 |
| 7750 新代 | — | — | 0 | EFTS 0 筆 |

## 5. 精確率（獨立第二次判讀）

由沒參與建邊的 Sonnet 只看「主張＋原文證據」判斷：方向、是否為直接供需、代號是否對、占比的數字與年度是否對。分層隨機抽樣（SEC 與名單依列數比例、每層至少 15 列）。

| 輪 | 範圍 | SEC | 名單 | 合計 | Wilson 95% CI |
|---|---|---|---|---|---|
| 第 1 輪 | 修正前，40 列 | 21/25 | 14/15 | **35/40 = 0.875** | [0.739, 0.945] |
| 第 2 輪 | 修正第 1 輪問題後，另抽 34 列（排除已判） | 16/19 | 15/15 | **31/34 = 0.912** | [0.770, 0.970] |
| 兩輪合計 | | 37/44 | 29/30 | **66/74 = 0.892** | [0.801, 0.944] |

- 只看「邊存不存在、方向與代號」（占比錯不算）：69/74 = 0.932，[0.851, 0.971]。
- 錯誤類型與處理：
  - 占比年度錯（3 列）：同一句列了多年數字，或代表句是別年措辭。→ 改成逐份文件核對，多年多數字的句子不放占比（§2.2 第 7 點）。
  - 次階或間接（2 列：Lenovo 名單的 ASE、透過 ASIC 廠的 TSMC）。→ Lenovo 欄位解析、分類器標「間接」者不建邊。
  - 非供需（2 列：DTS 授權給華碩、中華電的聯強銷售代理）。→ 改成授權或不建邊；保險經紀與保險公司之間的關係全部改為 other。
  - 方向反（1 列：保險經紀）。→ 同上。
- 判讀正確的抽樣列 `verified=spot`；其餘 `none`。判讀檔：`raw/overseas/verify/judgments*.jsonl`、`sample_round2.jsonl`。⚠️ 第 1 輪的抽樣檔 `sample.jsonl` 被第 2 輪抽樣時覆寫（程式錯誤，已修），第 1 輪的判讀與理由仍完整保留在 `judgments.jsonl`。
- 樣本小，CI 寬；SEC 的 C 級（234 列）錯誤率可能較高，使用時可先只用 A、B。

## 6. 重跑

在 `TZZ/圖譜資料/` 下，Python 用 `C:\Users\E2546\AppData\Local\Python\bin\python.exe -I -X utf8`：

```
scripts/relations/overseas_edgar.py count          # 各片語命中數（快取）
scripts/relations/overseas_edgar.py search         # 全部命中 -> raw/overseas/edgar/hits.csv
scripts/relations/overseas_edgar.py search --extra --forms "S-1,F-1,10-Q,S-4,F-4,424B4" --codes <代號...>
scripts/relations/overseas_edgar.py fetch          # 下載、轉文字、切句（已處理的跳過）
scripts/relations/overseas_edgar.py units          # 去重成單位＋規則標記
scripts/relations/overseas_edgar.py batches --round 1|2   # 待判單位 -> raw/overseas/edgar/batches/（給分類 agent）
scripts/relations/overseas_edgar.py filings --ciks <...>  # submissions（valid_to 用）
scripts/relations/overseas_lists.py fetch | text | lines <公司> [--all-lines] [--width N] | expand <公司> | tier
scripts/relations/overseas_build.py all            # edges.csv＋覆蓋報告
scripts/relations/overseas_verify.py sample|score
```

- 全部回應都有快取，重跑不重抓。LLM 判讀結果在 `raw/overseas/edgar/classified/*.jsonl` 與 `raw/overseas/lists/*/llm_*.csv`；`build` 只讀這些檔，所以不呼叫 LLM 也能重現 `edges.csv`。新增文件或名稱時，`batches` 只會挑出還沒判過的單位。
- `rel_id` 穩定：沿用既有 `edges.csv` 的編號，新列往後編；被移除的列編號不重用。
- 人工更正都留檔：`raw/overseas/edgar/classified/zz_opus_corrections.jsonl`（17 個單位）、`raw/overseas/lists/{dell,samsung,microsoft}/llm_lines.csv` 中 `mapping_basis` 以「Opus review」開頭的列。

## 7. 已知問題

1. **2020 年後具名減少**：Reg S-K 101(c)(1)(vii) 在 2020-11 修訂後不再要求具名 10% 客戶，10-K 的具名客戶句明顯變少（SEC 列每年由 2013 的 224 降到 2024 的 140）。2020 年後主要靠名單。
2. **名單發布公司多不在 `nodes.csv`**：Dell、HP、Lenovo、Cisco、Microsoft 的列目前 `dst` 空白，只算「可解析」。Dell 在 2013-10～2018-12 是私有公司，那段沒有股價。
3. **合併、改名的節點**：3711（2018 成立）、3718（2025 成立，中光電 5371 的控股）、6770（力晶→力積電）、3481（奇美電→群創）對到現行代號，但這些代號在早年沒有股價或股價不連續；整合時要用 `same_as` 接上舊代號（2311、2325、5371 等），`notes` 已註明。
4. **SPIL 在 2018-04-30 前**一律不解析（當時是獨立上市的 2325）；部分分類器把這些句子標成 other，部分標成 foundry，對建邊結果沒有影響。
5. **Wistron 與 Wistron NeWeb**：常只印「Wistron」，已依同一申報公司其他年度的全名判定（`entity=6285`），仍可能有漏判。
6. **占比**：只有 80 列有 `weight`，全部是客戶占申報公司營收；「我們 70% 晶圓來自 TSMC、GlobalFoundries、MagnaChip」這類合計值不放。
7. **2025-01～2025-05 的 10-K** 本層沒查（範圍到 2024-12-31），既有 S2 從 2025-06 起；這幾個月的年報兩邊都沒有。
8. **名單的發布日**大多用 Wayback 第一次擷取日（保守、可能晚好幾個月），只有 Apple 三版與 Lenovo 三版有較準確的日期。
9. **C 級邊**（SEC 234 列）包含合約剛簽、驗證階段或混合名單，精確率較低。
10. EFTS 每個查詢最多回 10,000 筆；這輪最多的「Taiwan Semiconductor Manufacturing」946 筆，沒有碰到上限。

## 8. 需要使用者決定

1. **「代工」要不要算 `supplier_of`**：目前算（926 個單位，佔 SEC 邊的大半）。不要的話用 `notes` 的 `label=foundry` 篩掉。
2. **名單發布公司與外國申報公司要不要建節點**：Dell、HP、Lenovo（HKEX:0992）、Cisco、Microsoft，以及 `ticker=` 的美股申報公司。建了之後，「可解析」就變成「有股價」（2013 年 42→53 檔，2024 年本層 45→61 檔）。
3. **Sharp→鴻海、Coretronic→3718、ASE Inc.→3711** 這類「對到現行上市母公司」要保留還是拆成獨立節點。
4. **日本 EDINET**：要不要註冊 API key 再做。
5. **Amazon（aboutamazon 的品牌商品名單）與 Nokia、HPE 名單**要不要補。

## 9. 用過的網域

| 網域 | 用途 | robots.txt／條款 |
|---|---|---|
| `efts.sec.gov`、`www.sec.gov`、`data.sec.gov` | 全文搜尋、文件、submissions、代號表 | SEC 公開資料；≤4 次/秒，User-Agent 讀自 `raw/sec_user_agent.txt` |
| `web.archive.org` | Wayback 存檔與 CDX 查詢 | robots.txt 404（無限制）；每次請求間隔 ≥2 秒；只在原網站 robots 也允許時才用存檔 |
| `www.apple.com`、`images.apple.com` | 只讀 robots.txt（內容取自 Wayback） | 無 AI 限制 |
| `s203.q4cdn.com` | Apple FY2023 名單 | robots.txt 404 |
| `content.dell.com`、`www.dell.com`、`i.dell.com`、`www.delltechnologies.com` | 只讀 robots.txt | 無 AI 限制，路徑未禁止 |
| `h20195.www2.hp.com`、`www.hp.com` | 只讀 robots.txt | h20195 為 404（curl；Python 驗不過憑證鏈，未關閉驗證，見 `raw/overseas/robots/*.manual`）；www.hp.com 明文允許 ClaudeBot |
| `www.cisco.com` | 只讀 robots.txt（WebFetch；curl 被 Akamai 擋 403） | ClaudeBot 群組只有 Allow；`*` 群組未禁止該路徑 |
| `static.lenovo.com`、`www.lenovo.com` | 只讀 robots.txt | www.lenovo.com 明文允許 ClaudeBot |
| `images.samsung.com`、`www.samsung.com` | 只讀 robots.txt | 無 Claude 限制 |
| `cdn-dynmedia-1.microsoft.com` | 只讀 robots.txt | 404 |
| 網路搜尋（TechCrunch、Fortune、TrendForce、9to5Mac、Engadget、Apple Newsroom 等） | 查 Apple 名單的發布日 | 只讀搜尋結果 |
| **未使用**：`www.amazon.com`、`www.nintendo.co.jp`（robots.txt 擋 ClaudeBot）、`sustainability.aboutamazon.com`（允許但這輪未收）、`hpe.com`（連不上） | | |

## 更新紀錄

- 2026-10-16：建立。
