# mops_material：重大訊息中的具名交易相對人

> 2026-10-16 建立，2026-10-17 定稿。目的：從 MOPS 重大訊息找出「年報沒寫、但公告裡看得到」的具名交易對象（買賣、設備採購、承攬、資金貸與、背書保證、合作、授權、合資、終止），補 150 檔的鄰居，並把歷史延伸到 2013。
> 格式遵守 [../README.md](../README.md)。範圍只有比賽 150 檔（`nodes.csv` graph_tier=T0）；T1 公司不做。

## 0. 結果摘要（2026-10-17）

| 項目 | 數字 |
|---|---|
| 內文快取（T0、priority ≤ 3） | 7,141／7,184 則；缺的 43 則全是 2311 日月光（MOPS 回「不繼續公開發行」，抓不到） |
| 抽取 | 規則抽取 2,832 則；LLM 批次 0001–0068 共 4,583 則（Sonnet），逐批 `assemble`＋`verify` 通過 |
| `edges.csv` | 13,421 列：`contract` 9,322、`supplier_of` 4,099；`confidence` A 10,011、B 3,410；`check` 輸出 `PROBLEMS: none` |
| 來源比例 | `llm:claude-sonnet-5-5` 6,846 列、`rule` 6,575 列；其中只靠主旨（`from_subject_only`）1,913 列 |
| 旗標 | `集團內` 2,236、`low_relevance` 1,969、`brand_match` 410、`terminated` 104（皆保留在 `notes`，不丟） |
| 精確率（`contract` 列抽 60） | 58／60＝96.7%（Wilson 95% CI 88.6–99.1%）；分層加權 98.1%。見 §6 |
| 覆蓋 | 150 檔中 112 檔有邊；排除 low 與集團內／關係人／brand_match 後 83 檔有外部鄰居、全部有股價。原本零邊 83 檔中 41 檔補到外部且有股價的鄰居，含 low／集團內共 58 檔。見 §7 |

## 1. 產出

| 檔案 | 內容 |
|---|---|
| `edges.csv` | 關係邊。每個具名相對人一列 `contract`；明確是供貨／採購的另加一列 `supplier_of`（src＝供應商、dst＝客戶）。其中 60 列 `verified=spot`（精確率抽樣） |
| `terminations.csv` | 97 筆。公告明講終止／解除／取消與某相對人的合約或交易（將來可用於 `edges.csv` 的 `status=ended`） |
| `coverage.csv` | 150 檔逐年（2013–2024）覆蓋，12 年加合計一列（三種口徑，見 §5、§7） |
| `zero_edge_status.csv` | 原本在 `edges.csv` 零邊的 83 檔，各自在本來源的狀態：`external` 41、`group_or_low_only` 17、`none` 25 |
| `unresolved_counterparties.csv` | 2,859 個解析不到 `node_id` 的相對人，依出現次數排序，給整合步驟決定要不要建新節點 |
| `precision.csv` | 精確率核對結果（§6） |

## 2. 端點與網域

只用新版 MOPS：`https://mops.twse.com.tw/mops/api/…`（JSON POST，頁面是 Vue SPA，但 API 不需要 JavaScript，`requests` 直接打即可，不需瀏覽器）。

| 用途 | 端點 | 參數 | 回傳 |
|---|---|---|---|
| 單一公司、單一年度的全部重大訊息清單 | `POST api/t05st01` | `{"companyId":"2412","year":"102","month":"all","firstDay":"","lastDay":""}`（民國年；`firstDay`、`lastDay` 必須給空字串，省略會回 `code 500 傳入參數異常`） | 每列：代號、簡稱、發言日期、發言時間（到秒）、主旨、詳細資料鍵 `{companyId, marketKind, enterDate, serialNumber}`。**沒有條款欄** |
| 單則內文 | `POST api/t05st01_detail` | 上一列的詳細資料鍵 | 序號、發言日期、時間、發言人、主旨、**符合條款**、事實發生日、**說明全文** |
| （查過、沒用）當日全市場清單 | `POST api/t05st02` `{"year","month","day"}` | | 全市場一天一頁、只有主旨（含前一日 17:30 後），不含內文 |

- 沒有一次取多則內文的參數（省略 `serialNumber` 回 `請輸入序號`），所以**內文一則一請求**，這是本來源的時間瓶頸。
- 查無資料回 `{"code":406,"message":"查無相符資料"}`（例如還沒上市的年份），會被快取。
- 2026-10-16 讀 `https://mops.twse.com.tw/robots.txt` 回 HTTP 404（沒有 robots.txt）。MOPS 本身的使用條款沒找到；TWSE 網站使用條款第 6 條禁止自動化下載（見 research/29），沿用隊伍「低速抓取、自負條款風險」的決定。
- 間隔：所有行程共用一個檔案鎖，**任兩個請求的開始時間相隔 ≥ 3.2 秒**（`mops_material_common.RateGate`）。全部回應快取在 `raw/mops_material/http/<api>/`，重跑不重抓。
- 沒用 `mopsov.twse.com.tw`、`doc.twse.com.tw`。回應中的 `tradingUrl`、`financialUrl` 指向 mopsov，沒有打。
- 用過的網域：`mops.twse.com.tw`（只有這一個）。

## 3. 流程與腳本（`scripts/relations/`）

```
mops_material_fetch.py lists --tier T0|T1     # 清單：每家 × 2013–2024 每年一請求
mops_material_prefilter.py                    # 主旨預篩 → raw/mops_material/candidates.csv（含類別與優先序）
mops_material_fetch.py details [--max-priority N]   # 依優先序抓內文
mops_material_extract.py compile | rules | batches  # 內文 → 規則抽取；其餘切成 LLM 批次
mops_material_extract.py batches --size 75 --max-priority 3   # 新內文切批（已在 llm/in/ 的不重切）
（一批一個 Sonnet 子 agent：讀 raw/mops_material/llm/in/batch_NNNN.jsonl，每 15 行寫一個 llm/parts/batch_NNNN.pPP.jsonl；
  mops_material_extract.py assemble batch_NNNN 合成 llm/out/ 並逐 part 檢查，再 verify batch_NNNN；提示詞在 extract.py 的 LLM_PROMPT）
mops_material_build.py                        # 解析節點、建邊、終止、覆蓋
mops_material_precision.py sample | score     # 精確率抽樣與計分
```

全部可重跑：網路回應、LLM 輸出、`rel_id` 對照表（`raw/mops_material/rel_id_registry.csv`）都存在 `raw/` 下，重跑 `build` 會得到相同的 `rel_id`。LLM 那一步本身不能自動重跑（要派 agent），但輸出已存檔。

**前身代號**（控股公司轉換，歷史留在舊代號）：3711 日月光投控 ← 2311 日月光；3718 中光電投控 ← 5371 中光電；3715 定穎投控 ← 6251 定穎。舊代號的公告建邊時公司端寫成新代號，`notes` 標 `src_filer=<舊代號>（前身代號）`。矽品 2325 是合併對象不是前身，沒有收。

## 4. 預篩規則（只看主旨；清單 API 沒有條款欄）

依序判斷（`mops_material_prefilter.py`）：

1. **排除**例行公告（永遠沒有交易相對人）：法說會、財報、股東會、股利、除權息、營收、自結、董監與經理人、發言人、異動、澄清報導、地震颱風、章程、庫藏股、罰鍰、上市櫃、現增與 CB 作業、內控、評等…（正規式 `EXCLUDE`）。主旨開頭的「董事會決議／通過／核准」先拿掉再比對，避免把「董事會決議取得設備」當成人事公告。主旨若含明確交易動詞（資金貸與、背書保證、簽訂、簽署、策略聯盟、合資、授權、決標、得標、訂單、採購案、購置、處分股權／設備／土地）則不排除。
2. **類別**（先中先得）：資金貸與 `loan`、背書保證 `guarantee`、終止 `termination`、授權 `license`、合資 `jv`、策略聯盟／合作／MOU `alliance`、合併收購 `mna`、合約／訂單／採購／決標／承攬 `contract`、取得或處分資產 `asset`。
3. **標的類別**（主旨去掉「代子公司××公告」前綴後判斷）：有價證券（公司債、基金、理財、商業本票、授信資產…）`securities`、不動產（土地、廠房、使用權資產、新建工程…）`real_estate`、股權 `equity`、其他（多為設備、系統、原料）`other`。
4. **點名零邊公司**：主旨含原本零邊 83 檔的簡稱或全名（且不是自己發的）→ 不論有沒有交易動詞都列入，類別記 `mention`。
5. **抓內文的優先序**：1＝零邊非金融公司的交易／設備公告與點名零邊公司的公告；2＝零邊金融公司的合約、聯盟、合資、併購、授權；3＝其他 T0 的交易／設備（同一家同一年同一種主旨輪流抓，中途停也能平均分布）；4＝T1 交易；5＝資金貸與、背書保證（幾乎都是集團內）、不動產、股權；6–8＝有價證券；主旨已寫出相對人名稱者（例：「取得帆宣系統科技股份有限公司供營業用之廠務設備」）在 1 以外一律＋10 延後，因為內文只多提供金額。

**沒抓內文的候選公告**不丟：若主旨寫出相對人（「取得／向／訂購 XX 公司…」「處分…予 XX 公司」「與 XX 公司簽訂／合作」「對 XX 公司資金貸與／背書保證」），用主旨建邊，`notes` 標 `from_subject_only`、沒有金額（confidence B）。

## 5. 抽取與建邊

**抽取**：
- 規則（`extracted_by=rule`）：三種標準申報表——取得或處分資產表的「交易相對人及其與公司之關係」／「契約相對人及其與公司之關係」、資金貸與表的「接受資金貸與之 (1)公司名稱」、背書保證表的「被背書保證之 (1)公司名稱」——在**只有一個、乾淨可切開的公司名稱**時直接讀；金額取該表的交易總金額（排除每股／單價），關係取同欄文字與「本次交易為關係人交易：是／否」。
- LLM（`extracted_by=llm:claude-sonnet-5-5`）：其餘（自由文字的合約、聯盟、合資、併購、多個相對人、名稱夾雜說明文字）由 Sonnet 子 agent 依 `extract.py` 的 `LLM_PROMPT` 抽取，同一則若有 LLM 結果就用 LLM 的。內文先刪掉估價師、會計師意見等樣板欄位再送。
- 只收具名公司或機構；匿名、自然人、主管機關、會計師、承銷商、訴訟對手不收。

**建邊**（`mops_material_build.py`）：
- 每個相對人一列 `contract`。方向依相對人角色：賣方／承包商→ `src`＝相對人、`dst`＝本公司；買方→反向；資金貸與、背書保證→ `src`＝本公司（貸與人／保證人）、`dst`＝對象；授權方→ `src`＝授權方；股權標的（investee）→ `src`＝本公司；合作夥伴、合資→無向（`directed=N`，`src`<`dst`）。
- **另加 `supplier_of`**：設備、原物料、系統或服務採購（含廠務、無塵室、機電系統）與銷售合約，且不是 low_relevance。
- `confidence`：具名＋金額＝A；具名＝B。`weight`＝新台幣金額（`weight_type=amount_twd`）；外幣金額只寫在 `notes`（`金額=… USD`）。多個相對人共用一份合約時，每列都填整筆合計，**加總前要去重**。
- `valid_from`＝公告（發言）日期；`period`＝公告年月；`valid_to` 留空（重大訊息沒有「關係結束」的時間，除非另有終止公告，見 `terminations.csv`）。
- `src`／`dst` 解析：`ref/name_dict.csv`（全名、簡稱、英文簡稱）、`nodes.csv`（名稱、括號內名稱、aliases）、`ref/alias.csv`；去掉「股份有限公司／(股)公司／分公司」、臺→台、去掉「台灣／美商／日商…」前綴再比一次。外國集團在台子公司只對到已存在的母公司節點（目前只有 ASML、LRCX、KLAC 在 `nodes.csv`），`notes` 標 `resolved_via=parent`。解析不到留空。
- 公司端：一律寫發布公告的 T0／T1 節點；「代子公司××公告」時 `src_raw`／`dst_raw` 寫子公司名，`notes` 標 `actor=子公司:××`。相對人解析後等於公司本身（例：子公司向母公司買）的列丟掉（自我迴圈）。

**`notes` 欄位**（`;` 分隔）：`細類`、`role`、`相對人角色`、`intra_group`（Y＝原文寫明子／母／孫公司、關係企業、採權益法；N＝原文寫非關係人；?＝未載明）、`related_party`、`相對人關係`（原文）、`條款`、`主旨`、`標的`、`金額`、`actor`、`resolved_via`、旗標：
- `集團內`：`intra_group=Y`。
- `brand_match`：相對人名稱與發布公司（或代為公告的子公司）同一個兩字字頭（富邦金↔富邦產險、統一↔統一證券），疑似集團內但原文沒寫。
- `low_relevance`：不動產買賣、租賃、有價證券、建物營造與建築師／景觀／室內裝修、向銀行借款（含聯貸銀行）、政府機關／學校／財團法人、金融業（含投資子公司）的股權投資。**保留不丟**，整合時可濾掉。
- `from_subject_only`、`terminated`、`補充或更正公告`、`src_filer=<舊代號>（前身代號）`。

**集團內與外部的區分**（給整合用）：覆蓋統計的「外部」口徑排除 `intra_group=Y`、`related_party=Y`、`brand_match` 三者（保守）。資金貸與與背書保證幾乎都落在集團內。

## 6. 精確率

`mops_material_precision.py sample` 對 `contract` 列（9,322）依抽取來源分三層各抽 20 列，共 60 列；兩個獨立的 Sonnet agent 各判 30 列，判準見 `raw/mops_material/precision/JUDGE_PROMPT.txt`（只看公告原文，判相對人、方向、集團旗標、金額）。`verdict=correct` 要求相對人與方向都對。判讀結果 `judged_*.jsonl`，`score` 後抽到的列在 `edges.csv` 標 `verified=spot`。

| 層 | n | correct | 精確率 | Wilson 95% CI | group_flag_ok | amount_ok | 母體列數 |
|---|---|---|---|---|---|---|---|
| llm | 20 | 20 | 100% | 83.9–100% | 100% | 100% | 4,837 |
| rule_form | 20 | 20 | 100% | 83.9–100% | 100% | 95% | 2,725 |
| subject_only | 20 | 18 | 90% | 69.9–97.2% | 100% | — | 1,760 |
| 合計（未加權） | 60 | 58 | 96.7% | 88.6–99.1% | 100% | 94.9% | 9,322 |

分層加權（依母體列數）98.1%。`subject_only` 的 `amount_ok=0` 是因為這層沒有金額（無內文），不是金額錯，不應納入解讀。兩筆錯誤都在 `subject_only`：標的合夥被當成賣方（實為被投資方）、名稱混入持有人而非單一實體。

限制：
- 樣本只有 20 列／層，信賴區間下界 83.9%（llm、rule_form）與 69.9%（subject_only）才是保守可說的數字。
- 判讀者與 LLM 抽取層都是 Sonnet，不是獨立模型；`llm` 層 20／20 可能偏樂觀。
- 抽樣只涵蓋 `contract`，`supplier_of` 是由 `contract` 衍生（細類＋非 low_relevance），未另外抽樣。
- 重建 `edges.csv`（`build`）會洗掉 `verified=spot`，重建後要再跑一次 `precision.py score`（`judged_*.jsonl` 仍在）。

## 7. 覆蓋

`coverage.csv` 三種口徑（累計為 2013 起逐年累加，「有股價鄰居」指鄰居節點在 `nodes.csv` 有股價）：

| 口徑 | 2013–2024 有邊的 T0 檔數 | 其中有股價鄰居 |
|---|---|---|
| all（全部邊） | 112／150 | 109 |
| 排除 `low_relevance` | 89 | 89 |
| 再排除 集團內／關係人／`brand_match`（外部口徑） | 83 | 83 |

外部口徑逐年（當年有外部邊的 T0 檔數）：2013 年 27、2014–2019 年 12–21、2020–2021 年 28–33、2022–2024 年 11–29；累計有股價者 2013 年 25 檔、2019 年 56、2024 年 83，所以 2013–2016 年早期可用的圖明顯比後期稀疏。

原本在 `edges.csv` 零邊的 83 檔（與上表外部口徑的 83 是巧合，不是同一批）：

| 狀態 | 檔數 | 說明 |
|---|---|---|
| `external` | 41 | 有外部且有股價的鄰居 |
| `group_or_low_only` | 17 | 只有集團內或 low_relevance 的邊 |
| `none` | 25 | 本來源也沒有任何邊 |

## 8. 已知問題與待使用者決定

已知問題：
- **2311 日月光**（前身代號，併入 3711 日月光投控）MOPS 已不提供內文，43 則只能靠主旨。
- **只靠主旨的列**：1,913 列（`from_subject_only`，confidence B、無金額）。精確率較低（§6 的 `subject_only` 層 90%），整合時可依需要濾掉。
- **priority 超過 3 的 T0 公告**（4 則）沒有抓內文也沒送 LLM；T1 公告完全不在範圍內，`build` 只讀 `tier=T0`（`mops_material_build.py` 的 `main()` 與 `subject_only()` 各有一個 T0 條件，若要保留 T1 列把兩處條件拿掉）。
- **時點**：`valid_from`＝發言日期；同日 17:30 後發布的公告也算當日，使用規則 `valid_from < t` 已保守。`mops_material_check.py` 允許 `valid_from` 晚於 `source_ref` 的 `enterDate`（保守方向），只有早於才算偷看。
- **金額**：外幣金額只寫在 `notes`，`weight` 空；多個相對人共用一份合約時每列都填整筆金額，加總前要去重。
- **抓取順序**：同優先序內「同公司同年同主旨輪流抓」，所以各年份分布平均，2330 的重複設備訂單（約 800 則）最後才抓完。
- **一次中斷**：2026-10-17 16:12 續抓到 2330 時遇到 `ConnectionResetError 10054` 與本機 DNS 解析失敗，依規則第一個 WARNING 即停；確認 DNS 恢復後從原處續抓，已快取的未重抓，後續沒有 WARNING、沒有 429、沒有 `failures.log`。
- LLM 批次 0065、0068 曾因 Sonnet 用量上限（429）中斷，之後重派／補驗，與抓取無關。

待使用者決定：
1. **`unresolved_counterparties.csv`**（2,859 個）要不要建新節點、`suggested_listed_parent` 對到的母公司要不要採用——屬整合步驟，本來源沒有動。
2. **整合時 `low_relevance`（1,969）、`集團內`（2,236）、`brand_match`（410）要不要濾掉**——本來源全部保留並標在 `notes`。
3. **T1 公司**是否要補（需另抓內文）。
