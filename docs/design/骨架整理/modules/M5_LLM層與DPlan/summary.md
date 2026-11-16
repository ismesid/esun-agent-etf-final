# M5 LLM 層與 D-Plan 產生｜摘要

標籤說明見 [glossary](../../glossary.md)。對應設計的⑤LLM 層。

## 職責

LLM **只寫文字**：把結構化事件抽出來、把程式算好的決策翻成可讀的推論與反方證據。D-Plan 的數字、決策、委託全由程式填，LLM 不預測報酬、不決定權重。

本模組同時暫代「D-Plan 組裝者（runner）」：把程式欄位與 LLM 文字拼成一份 D-Plan 草稿、反算 `posture`、填 `agent_metadata`。設計六層沒有 runner 這一格，這是整理者的歸屬假設（open_questions 缺6）。

## 子功能

| 角色 | 模型 | 工作 |
|---|---|---|
| 事件抽取 | Gemini Flash-Lite | 重大訊息／新聞／法說會 → ticker、type、direction、source_id |
| D-Plan 撰寫 | Gemini Flash | 依程式算好的決策、SHAP 前幾名特徵、observations 寫推論；只能引用 observations 內的數字 |
| 反方證據 | Gemini Flash | 為每筆推論寫 `counter_evidence` |
| 事件日檢討 | Gemini Pro | 約 10 次（10/29、11/10、11/12、11/16、約 11/19）；輸出去向原文沒寫 |

## 內部流程

```mermaid
flowchart LR
    D["M4 決策與委託"] --> W["LLM 撰寫<br/>inferences・logic・counter_evidence"]
    F["M2 事實與來源"] --> O["observations<br/>(程式填)"]
    X["M3 SHAP 特徵"] --> W
    O --> W
    W --> P["D-Plan 草稿"]
    O --> P
    P --> V["M6 驗證層<br/>regex 核對數字出自 observations"]
```

regex 核對由「驗證層」做（設計§3⑤），即 M6；驗證失敗後怎麼處理，原文沒寫。

## 重要事項（為什麼重要）

- **數字交給程式、文字交給 LLM**：成熟框架（ai-hedge-fund v2、FinRobot、nofx、Man Group）都朝這個方向收斂；設計另引用 research/02 說 LLM 自報信心與實際績效脫鉤、規則只寫在 prompt 裡會被繞過（該出處的證據品質有疑慮，見 detail）。
- **只能引用 observations 的數字**（evidence_id 模式），由驗證層用 regex 核對，這是可核對性要求的核心。
- **預算**：額度 $20，估計全期用 $6–8；Vertex 價格未查證；額度需完成 Google Cloud 指定課程且限前 750 隊（狀態不明）。
- **說明書也必須由 Agent 產製**，W3 規劃由 Agent 產出，但產製流程歸哪個模組原文沒寫（open_questions 缺1）。

## Common sense

- 設計的分工原則是「數字交給程式、文字交給 LLM」（設計§2-2），理由是上述框架趨勢與自報信心脫鉤；不是 LLM 一定算不準數字。
- 抽檢重跑要用同一版本，所以模型版本、temperature 0、prompt 版本都要固定並記錄。
