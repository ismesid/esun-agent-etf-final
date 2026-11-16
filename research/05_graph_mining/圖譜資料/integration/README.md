# 整合層（integration/）

> 2026-10-17 夜建立。把主表 `edges.csv` 與 `relations/` 六個來源合成一張多關係圖，新節點另存。
> **沒有改任何來源檔、`nodes.csv`、`edges.csv`、`disclosures.csv`、`ref/`，沒有連網，沒有 commit。** 依據是 [圖探勘_多關係圖建置交接.md](../../圖探勘_多關係圖建置交接.md) §5-4：「不改 `nodes.csv`，新節點另存」。

## 0. 一分鐘版

| 項目 | 結果 |
|---|---|
| 合併後的邊 | `edges_all.csv` 70,598 列（主表 1,540＋六個來源 69,058）；來源檔逐列複製，原有 id 與欄位 0 處被改 |
| 新節點 | `nodes_added.csv` 6,694 個：來源已在用但 `nodes.csv` 沒有的台灣代號 1,612、沒有 id 的具名相對人併成 5,057 個實體、上市母公司候選 25 |
| 具名端點解析 | 三個來源（年報、重大訊息、海外揭露）19,729 個沒 id 的端點，19,502 個補上；剩 227 條邊留空（匿名代號 44 種、集合體 26 種、一格寫多方 34 種） |
| 建議子集 | `in_default=Y` 47,827 列；排除原因見 §4 |
| 覆蓋（150 檔，7/1 當日有股價鄰居） | 供應類 2013 年 51 檔 → 2024 年 131 檔；真實業務聯集（供應＋持股＋集團＋關係人）89 → 138 檔；見 §5 |
| 仍為零 | 真實業務聯集 2013–2024 都沒有有股價鄰居：8 檔（§5）；供應類：15 檔 |
| 檢查 | `90_check.py` 輸出 `PROBLEMS: none`；`open_data` 照它自己的逐月口徑重現 36／36 個數字全相同，`group` 的 4 個數字全相同 |

**這一層最大的發現**：具名解析替「有股價鄰居」的覆蓋只多加 1–7 檔（新節點大多是未上市或外國私人公司，沒有股價）。它的價值在別處：新節點讓**兩檔 T0 共用同一個相對人**變成可見——2024 年有 193 個新節點被 ≥2 檔 T0 共用，連出 499 對 T0（涉及 101 檔）。這是共同客戶／共同供應商訊號，不是價格鄰居。

## 1. 檔案

| 檔案 | 內容 |
|---|---|
| `nodes_added.csv` | 新節點，欄位與順序和 `nodes.csv` 完全相同 |
| `nodes_added_meta.csv` | 每個新節點的 `origin`（dangling_code／counterparty_cluster／listed_parent）、併入幾種寫法、端點數、出現在哪些來源 |
| `name_resolution.csv` | 具名端點原文 → `node_id` 對照，含 `cls`（entity／anon／pooled／multi…）與 `method`（dict／cluster／parent_name／footnote+…／none） |
| `node_links.csv` | 節點連結：`code_change`（改制換代號）3、`rename` 1、`parent_candidate`（子公司→上市母公司，regex 比對，confidence low）80。**不寫進 `nodes.same_as`** |
| `edges_all.csv` | 合併邊，欄位見 §4；用 `source`＋`rel_id` 回來源檔查 `notes`、`snippet`（本檔不帶，避免過大） |
| `coverage_by_year.csv` | 年（2013–2024）× 口徑（id／eq／eq+parent）× 種類，T0 有幾檔有鄰居、有幾檔有股價鄰居 |
| `coverage_t0.csv` | 逐檔：各口徑×種類有幾年有股價鄰居、最早哪一年 |
| `edge_weights.csv` | 邊權重表（44,357 列）：各來源本來就有的權重，統一成 0–1；見 §9 |
| `../scripts/integration/` | `common.py`、`10_nodes.py`、`20_edges.py`、`30_coverage.py`、`90_check.py`；依序執行，皆為 `python -X utf8 scripts/integration/<檔名>` |

## 2. 假設（使用者回覆「都做」，沒有逐題選擇；以下是我的解讀，要推翻請說）

1. **稀疏度口徑**：不二選一，並列。覆蓋表同時給 `supply`（建議子集）、`supply_nonfin`（再排除年報借款／保險）、`supply_unfiltered`（含重大訊息 low_relevance／集團內／brand_match）。
2. **節點範圍**：上市母公司候選與未上市相對人都建，但**不替 `group` 的持股法人建節點**（16,783 個端點是持股的投資公司、創投、個人；`group` 自己已把它們折成 `same_group` 邊，另建節點不增加資訊，也不會有股價）。
3. **旗標不刪列**：所有邊都留，旗標寫在 `flags`；`in_default` 只是建議子集，預設排除重大訊息的三種旗標（沿用 `mops_material` README 的口徑）。
4. **新節點另存**：依主計畫，不動 `nodes.csv`。`same_as` 同樣只放 `node_links.csv`。

## 3. 節點

- **dangling_code 1,612**：來源邊已經使用、`nodes.csv` 沒有的台灣代號。1,564 個在 `ref/name_dict.csv`（`listed=Y`，名稱、市場、全名取自字典），48 個不在（看名稱是已下市或改名的公司，例：矽品、中華映管、日月光半導體製造、新光金融控股；`listed=N`，名稱取自邊上的原文）。`graph_tier=T1`。
- **counterparty_cluster 5,057**：沒有 id 的具名相對人。以正規化名稱併寫法（大小寫、標點、結尾的公司型態字詞；不做翻譯對應），460 組併了多種寫法（例：Applied Materials South East Asia 與 Lam Research International 各併 11 種）。id 為 `cpty_<slug>`，撞名加雜湊尾碼。`country=unknown`、`listed=unknown`；名稱含中文者 `T1`（3,205）、否則 `T2`（1,852）——這只是依既有慣例（`twp_` 台灣、`ext_` 國外）用文字推的，不是查證。刻意不用 `twp_`／`ext_` 前綴，因為不知道國別。
- **listed_parent 25**：`node_links` 候選母公司在 `nodes.csv` 沒有的，如 `NASDAQ:AMAT`、`TSE:8035`。**它們沒有價量資料**（`ref/node_sources.csv` 沒登記），所以覆蓋表把它們算成沒股價；補了價量資料才會改變覆蓋。
- 對應順序：`nodes.csv` 名稱／別名 → 年報人工對照 `name_map.csv` → 字典簡稱／全名 → 母公司本身 → 否則新實體。既有慣例原樣沿用：銀行、壽險子公司對到上市金控（例：台北富邦銀行 → 2881）。

## 4. 邊與建議子集

欄位：`rel_id source src dst src_raw dst_raw relation family directed weight weight_type confidence period valid_from valid_to source_type extracted_by verified src_res dst_res src_eq dst_eq src_parent dst_parent flags fin_sub in_default exclude_reason`。

- `family`：supply（supplier_of、contract）、related_party、owns、same_group、text_peer、tech_peer、io_link。
- `src_res`／`dst_res`：`orig`＝來源本來就有 id；其餘是本層補的方式；空白＝解析不到。
- `src_eq`／`dst_eq`：改制換代號、改名的等價類代表（3711←2311、3715←6251、3718←5371、Toyota 兩節點）；`src_parent`／`dst_parent`：候選母公司。**並列欄位，不覆寫 `src`／`dst`。**
- `flags`：low_relevance、集團內、brand_match、terminated、state_group（公股群）。`fin_sub`：年報 contract 細類為 loan／insurance。
- `in_default=N` 的原因（先到先得）：unresolved 17,010（其中 `group` 持股法人 16,783）、集團內 1,858、low_relevance 1,855、tech_peer weight<0.5 1,387、公股群 461、自環 144、io_link weight<0.01 56。門檻是「建議」，常數在 `20_edges.py` 開頭。
- `related_party_trade` 與 `same_group` 另成族群，不與供應類混用（主計畫建議）。

## 5. 覆蓋

「有股價鄰居的 T0 檔數」，7/1 當日，口徑 eq（併入換代號），只算 `in_default=Y`。「有股價」＝台股當年 6 月底有市值，或 `node_sources.csv` 的 `price_source` 不是 none。

| 種類 | 2013 | 2016 | 2019 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|
| supply（建議子集） | 51 | 75 | 86 | 97 | 122 | 131 |
| supply_nonfin | 51 | 75 | 86 | 97 | 115 | 123 |
| supply_unfiltered | 59 | 88 | 104 | 116 | 129 | 133 |
| owns | 67 | 71 | 70 | 72 | 74 | 76 |
| same_group（不含公股群） | 53 | 59 | 64 | 69 | 66 | 71 |
| related_party | 0 | 0 | 0 | 0 | 20 | 20 |
| **business**（上列四種聯集） | **89** | **104** | **108** | **114** | **130** | **138** |
| text_peer | 0 | 0 | 0 | 0 | 119 | 140 |
| tech_peer（≥0.5） | 48 | 65 | 72 | 83 | 87 | 86 |
| io_link（≥0.01） | 123 | 131 | 137 | 134 | 136 | 136 |
| union（全部，含相似度與產業層推估） | 130 | 141 | 143 | 144 | 146 | 147 |

- **union 不要拿來當覆蓋**：io_link 是產業層推估，單獨就蓋到 123–137 檔。
- 2023 年的跳升是年報類的邊（主表、`annual_report`）與 `text_peer` 最早的 `valid_from` 都是 2023 年（2023-04-11、2023-05-26），舊年報在 `doc.twse.com.tw`、仍未抓；不是真的「那年才有關係」。2013–2022 年的供應類只靠重大訊息（2013-01 起）與海外揭露（2012-01 起）。
- **2013–2024 沒有任何一年有股價鄰居**：
  - business（8 檔）：3163 波若威、3491 昇達科、4979 華星光、4991 環宇-KY、6415 矽力-KY、6446 藥華藥、7751 竑騰、7828 創新服務。
  - supply（15 檔）：上列 8 檔，加 1815 富喬、3081 聯亞、4772 台特化、6182 合晶、6510 精測、7750 新代、8358 金居。
- **對 [稀疏度逐檔表](../稀疏度逐檔表.csv) 的 36 檔**：supply 有 22 檔至少一年有股價鄰居、14 檔從沒有；business 有 29 檔至少一年有、7 檔從沒有。
- **解析的增量**（只用來源原有 id，對比補上具名後）：supply 2013 年 48 → 51、2016 年 68 → 75、2019 年 79 → 86、2024 年 130 → 131。新增的檔全是銀行相對人被對到上市金控（華南金 2880、兆豐金 2886、中信金 2891、富邦金 2881、國泰金 2882、元大金 2885、合庫金 5880）以及因此受益的 2347 聯強、3665 貿聯-KY、6274 台燿（它們的鄰居是合庫或富邦銀行）。這些邊的性質應是授信或借款，但重大訊息的 `contract` 沒有細類，沒逐筆確認，`supply_nonfin` 也過濾不掉（該口徑增量同上）。**所以具名解析對真實供應鏈鄰居的覆蓋增量實質上是零。**
- **共同相對人**（新價值）：supply 子集、2024-07-01，被 ≥2 檔 T0 共用的相對人 382 個（其中新節點 193 個），連出 T0 配對 1,981 對（新節點貢獻 499 對）；共用最多的新節點是 Dell（17 檔 T0）、HP（16）、Applied Materials South East Asia（12）。
- `eq` 與 `id` 口徑只差幾檔（換代號）；`eq+parent`（母公司候選當替身，上界）和 `eq` **完全相同**——候選母公司要不是已在 T0 有鄰居，就是沒有價量資料。

## 6. 品質

**自動檢查**（`90_check.py`，輸出 `PROBLEMS: none`）：欄位、id 唯一與存在、`(source, rel_id)` 唯一、各來源列數、`valid_from ≤ valid_to`；六個來源逐列與來源檔比對（欄位不同 0、原有 id 被改 0）；`open_data` 以它自己的逐月口徑（T0 自己當月要有市值、該年任一月有鄰居即算）重現 `io_link`、`tech_peer`、合計共 36 個數字全相同；`group` README §8 的 `owns`、企業集團（不含公股群）2013／2024 共 4 個數字全相同。`overseas` 用時間不變的上市判定，口徑不同，只做忠實複製。

**人工審閱**（我一個人，不是獨立判讀者）：看了全部字典／別名對應（59）、直接對到母公司（30）、母公司候選（80 條，依母公司分組）和隨機 14 組併寫法。發現並修掉的六個問題：
1. 公司型態字尾無差別截斷（「Zinc」會被截成「z」）→ 改成只截獨立的字詞。
2. `Cisco`、`聯想`、`Applied Materials` 的比對樣式誤中「新思科技」「睿思科技」「聯想控股」「Solar Applied Materials」「巨茂應用材料」→ 收緊樣式。
3. 「A 公司及 B 公司」一格兩方被當成單一實體 → 新增 `multi` 類不建節點（34 個原文）。
4. 「佳能株式會社」（日本 Canon）被我新加的「截株式會社」對到台灣「佳能」（2374）→ 取消該截斷。
5. 「科磊股份有限公司」「西門子股份有限公司」這類台灣子公司被直接當成母公司 → 帶地名或公司型態字的只建候選連結。
6. `SYNNEX CORP`（美國）被 `nodes.csv` 既有別名對到聯強（2347）→ 列入 `ALIAS_DENY`。

## 7. 已知限制

- **聚類只靠正規化名稱**：「Tokyo Electron」與「東京威力科創」、「ASML Hong Kong」與「艾司摩爾」不會自動併；只有 25 個母公司的樣式表能透過 `node_links` 連起來，且 confidence 為 low（例：`Hitachi` 樣式把 Hitachi Kokusai、Hitachi Chemical 這些曾獨立上市的公司也連到日立製作所）。其餘 5,000 多個實體可能有未併的重複，會把一個相對人的邊拆開、低估共用。
- 沒有查證相對人是否上市、國別。`listed=unknown`、`country=unknown` 就是這個意思。
- 一格多方原文（`multi`）和匿名代號（`anon`）留空，沒有拆成多條邊；匿名代號每年重編，解析不了。
- `terminated` 旗標只標記，沒有排除（邊的 `valid_to` 已反映）。
- 覆蓋只算到 2024；2025 年起 `market_cap_monthly.parquet` 不再更新（`group` 用 `shares.csv` 補，本層未做）。
- 同日 7/1 快照；沒有算「任一月」，所以數字會比 `open_data`、`overseas` 自己報的「該年任一個月」小一些。
- `edges_all.csv` 13.5 MB；`rel_id` 只在 `source` 內唯一，要合併請用 `(source, rel_id)`。

## 8. 待使用者決定（都沒做）

1. **要不要把 `nodes_added.csv` 接到 `nodes.csv`**（受保護檔案）。欄位與順序相同；`nodes_added.csv` 是 UTF-8 帶 BOM，接上時去掉標題列與 BOM。接上前建議先決定 6,694 個節點裡要不要只收 dangling_code（1,612，都是台灣代號，多數有股價）與 listed_parent（25），cpty 的 5,057 個是否留在本層。
2. **`same_as` 填進 `nodes.csv`**：3711←2311、3715←6251、3718←5371 與 Toyota 兩節點（`node_links.csv` 的 `code_change`、`rename`）。主計畫 §6-9 已列。`parent_candidate` 不建議填（confidence low）。
3. 是否替 25 個上市母公司補價量資料（`ref/node_sources.csv` 是受保護檔案）。
4. 是否把 `multi`（34）拆成多條邊、是否為 `group` 持股法人建節點（目前不建）。
5. 門檻：text_peer 相似度下限、io_link／tech_peer 的 weight 下限（現為建議值）、代工算不算供應邊（主計畫 §6-10）。
6. `related_party_trade` 要不要視為「集團內」一起排除；年報 `loan`／`insurance` 要不要算供應邊（`supply_nonfin` 並列）。

## 9. 邊權重（`40_weights.py` → `edge_weights.csv`）

**結論：供應邊沒有足夠的占比資料可以估計權重，預設維持等權。**表只整理來源本來就有的數字，沒有編造、沒有用報酬調整。

| 關係 | 邊數 | 有權重 | 權重是什麼 |
|---|---|---|---|
| supplier_of | 9,842 | 3,927（39.9%） | 占比（`share_of_supplier_sales`、`share_of_buyer_purchases`）**436 條（建議子集的 4.6%）**；其餘是重大訊息的單筆合約金額（TWD），**不是占比**，不能直接當權重 |
| contract | 13,652 | 5,035 | 全是單筆合約金額 |
| owns | 21,690 | 20,383（94.0%） | 持股比例 |
| io_link／tech_peer／text_peer | 4,235／5,300／4,378 | 100% | 產業關聯係數／專利相似度／文字相似度（統計推估，confidence D） |
| same_group | 10,195 | 0 | 無（集團成員） |

- **供應邊的占比只涉及很少的 T0**：以 T0 為供應商、有客戶占比的邊 129 條（16 檔 T0，占比中位數 10.5%、P90 21.2%）；以 T0 為客戶、有供應商占比的邊 229 條（32 檔 T0，中位數 13.8%、P90 41.9%）。所以占比加權的特徵在絕大多數 T0 上等於等權。
- **為什麼不估計權重**：`設計與理論筆記/供應鏈圖譜_邊權重流程圖.md` 的流程（等滲迴歸、階層收縮）要用報酬估參數，而且該文件自己寫「真實預期效應小於最小可偵測效應時，預設採用固定權重」。占比覆蓋 4.6%、涉及 T0 不到三成，這個條件成立。
- **占比加權怎麼用**（`graphfeat/family.py`，`weights="share"`）：有占比的鄰居用占比；沒有的鄰居拿「同一檔股票同一天已知占比的平均」；全沒有就等權；再對有值的鄰居正規化。這是登記裡的對照組（`supply_down_w`、`supply_up_w`），不是預設。
- **還能補的來源**：FY2019–FY2021 年報（段 2，尚未抓）會增加占比；合約金額除以供應商營收可以變成占比，但營收水準資料目前只有 TEJ 匯出的 260 檔，尚未接。

## 10. 重跑

```
python -X utf8 scripts/integration/10_nodes.py     # nodes_added、name_resolution、node_links
python -X utf8 scripts/integration/20_edges.py     # edges_all
python -X utf8 scripts/integration/30_coverage.py  # coverage_by_year、coverage_t0
python -X utf8 scripts/integration/90_check.py     # 檢查，輸出 PROBLEMS
```

來源有變動（例如 `mops_material` 重建）後，從 `10_nodes.py` 全部重跑；`cpty_` id 由正規化名稱決定，重跑結果穩定。
