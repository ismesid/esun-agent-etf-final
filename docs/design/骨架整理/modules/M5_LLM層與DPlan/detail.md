# M5 LLM 層與 D-Plan 產生｜細節

出處：**交接**＝[交接文件.md](../../../交接文件.md)，**設計**＝[架構設計草案_v0.md](../../../設計與理論筆記/架構設計草案_v0.md)。標籤見 [glossary](../../glossary.md)。

## 內部流程圖

圖重畫 §2 與 §4 的內容：D-Plan 各段由程式填還是 LLM 寫。

```mermaid
flowchart LR
    subgraph P["程式填"]
        SO["sources・observations<br/>上限 50／100"]
        DO["decisions・no_trade_decisions・orders<br/>M4 產生，orders 用官方公式"]
        RS["market_view 的 regime・stance<br/>規則產生"]
        PO["market_view 的 posture<br/>由委託淨流向反算"]
        MD["agent_metadata<br/>runner 自動填寫"]
    end
    subgraph L["LLM 寫文字"]
        EX["事件抽取（Flash-Lite）<br/>ticker・type・direction・source_id"]
        IF["inferences（Flash），上限 60 筆<br/>只能引用 observations 的數字<br/>premise_refs 指向 SHAP 對應的 observations"]
        CE["counter_evidence（Flash）"]
        LG["market_view 的 logic<br/>LLM 寫，模型原文沒指定"]
        RV["事件日檢討（Pro，約 10 次）<br/>輸出去向原文沒寫"]
    end
    N["M2 重大訊息・新聞・法說會"] --> EX
    EX -->|"事件旗標（未驗證）"| TO["→ M3／M8"]
    SH["M3 的 SHAP 前幾名特徵"] --> IF
    SO --> IF
    DO --> IF
    IF --> CE
    P --> AS["D-Plan 草稿<br/>M5 暫代組裝者（整理者假設）"]
    IF --> AS
    CE --> AS
    LG --> AS
    AS --> V["M6 驗證層<br/>regex 核對數字都出自 observations"]
```

## 1 設計原則

- 數字交給程式，文字交給 LLM；LLM 不預測報酬、不決定權重。成熟框架都朝此收斂（ai-hedge-fund v2、FinRobot、nofx、Man Group）。`[草案]`（設計§2-2；research/01、04）
- 自報信心與實際績效脫鉤；規則只寫在 prompt 裡會被繞過。`[草案]`（設計§6 引用 research/02 作為理由）
- **證據品質警示**（交接§6）：research/01–04 的引用要打折。ChatGPT micro-cap 實驗的 README 宣稱用真錢，評估報告標題卻寫 paper trading，最終值 research/03 寫 $82.88、research/02 推算為 $84.48（結算日不同）；nof1 Alpha Arena 官方沒公開 system prompt，網路流傳的是社群反推；Rallies Arena 真錢或模擬各來源矛盾；research/04 的 Bridgewater 2025 年報酬 11.9%、「錯誤率 8%→1.6%」找不到一手出處。`[未驗證]`

## 2 角色分工（設計§3⑤）`[草案]`

- **事件抽取**（Gemini Flash-Lite）：重大訊息、新聞、法說會 → 結構化事件（ticker、type、direction、source_id）。
- **D-Plan 撰寫**（Gemini Flash）：輸入是程式算好的決策、SHAP 前幾名特徵與 observations；輸出推論文字。**只能引用 observations 裡的數字**（FinRobot 的 evidence_id 模式），驗證層用 regex 核對。
- **反方證據**（Gemini Flash）：為每筆推論寫 `counter_evidence`（精簡版多空辯論）。
- **事件日檢討**（Gemini Pro）：約 10 次（10/29、11/10、11/12、11/16、約 11/19）。

## 3 執行規格

- 固定模型版本，temperature 設 0；output 價格包含 thinking tokens，要設 thinking budget。（設計§3⑤；research/13 §4）
- prompt 沿用 Alpha Arena 的教訓：寫明資料排序方向、定義術語、要求明確的失效條件。（research/02）。nof1 Alpha Arena 官方沒有公開 system prompt，網路版本是社群反推。`[事實]`（交接§6）
- 預算：額度 $20，估計全期 $6–8（Flash-Lite、Flash 為主，Pro 約 10 次）；Vertex 價格未查證。`[未驗證]`（交接§5）
- 額度條件：需完成 Google Cloud 指定課程，限前 750 隊；是否已完成 **狀態不明**。（交接§0）
- LLM 事件訊號未驗證，且 LLM 記得截止日前行情，只能用前測驗證。`[未驗證]`（設計§3②、§2-5）

## 4 D-Plan 各段由誰產生（設計§3⑤）`[草案]`

| D-Plan 段落 | 產生者 |
|---|---|
| `sources`、`observations` | 程式挑選事實，數字全由程式填（上限：sources 50、observations 100） |
| `market_view` | 規則產生 `regime`／`stance`；`posture` **由委託結果反算**；`logic` 由 LLM 撰寫 |
| `inferences` | LLM 撰寫；`premise_refs` 指向 SHAP 特徵對應的 observations（上限 60 筆；續抱的持股可共用同一筆推論） |
| `decisions`、`no_trade_decisions` | M4 程式產生 |
| `orders` | M4 以官方公式產生 |
| `agent_metadata` | runner 自動填寫 |

D-Plan 七層引用鏈的細節在撰寫指南（本層未展開）。`[官方規則]`

## 5 不採用

- 大師 persona agent：與主題一致性、可解釋性都差。
- 多輪辯論：每次決策要 11 次以上 LLM 呼叫，預算撐不住，也不會更嚴謹。
- 讓 LLM 預測報酬或決定權重。
- 出處：設計§6；research/01、02。

## 6 待確認

- 模型預測能否當推論依據？「抽檢重跑」是否指重跑整個 agent？`[待定]`（交接§3-4）
- 說明書由 Agent 產製（W3 排程），但產製流程是否與每日 D-Plan 共用本層尚未寫明。`[待定]`（設計§5、交接§5；open_questions 缺1）
- 事件日檢討（Gemini Pro 約 10 次）的輸出去向沒寫。`[待定]`（open_questions 缺2）
- 設計六層沒有 runner（D-Plan 組裝者）；本骨架暫把組裝歸 M5。`[待定]`（open_questions 缺6）
- regex 核對數字出自 observations 的動作屬「驗證層」（M6）；驗證失敗後的處理原文沒寫。`[待定]`

## 參考資料

- research/01（開源 LLM 交易框架）、research/02（公開真錢實驗）、research/04（機構級 AI 投資）、research/13 §4（LLM 預算）
- [D-Plan 撰寫指南](../../../競賽繳交/D-Plan_撰寫指南.md)、[D-Plan.schema.json](../../../競賽繳交/D-Plan.schema.json)
