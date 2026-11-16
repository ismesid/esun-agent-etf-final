# M2 資料層｜摘要

標籤說明見 [glossary](../../glossary.md)。

## 職責

蒐集所有模組需要的原始資料，每筆都存證（URL、抓取時間、原始回應），並標明「什麼時候才算可用」，確保只用 point-in-time 資料。

## 子功能

1. 價量與均價（TWSE／TPEx）
2. 籌碼（三大法人、融資融券）
3. 月營收與財報（MOPS、FinMind）
4. 重大訊息、法說會（MOPS）
5. 夜盤與期貨法人（TAIFEX 網頁）
6. 美股、ADR、匯率（yfinance）
7. 主動 ETF 持股（各投信 PCF）
8. 新聞（RSS、鉅亨）與存檔
9. 歷史回填（FinMind 免費版為主）

## 內部流程

```mermaid
flowchart LR
    SRC["外部來源<br/>TWSE・TPEx・MOPS・FinMind<br/>TAIFEX・yfinance・投信・新聞"] --> RAW["存原始回應<br/>URL＋fetched_at"]
    RAW --> PIT["對齊可用時間<br/>(point-in-time)"]
    PIT --> OUT["供應給 M3・M4・M5・M8"]
```

## 重要事項

- **前視陷阱**（最重要）：FinMind 財報 `date` 是季末、月營收 `date` 是次月 1 日，直接用會偷看未來；歷史的可用日要用法定截止日自己對齊。
- **均價要自算**：TWSE 不提供個股均價，只能用 成交金額÷股數；數值 14:28–14:42 會修正，17:30 才定稿。yfinance 的台股成交量對不上官方，不能用。
- **免費來源限制**（已決）：FinMind 免費版單檔查詢、每小時 600 次，回填要在 W1 一開始就排背景跑；FinMind 免費方案取不到主動 ETF 每日持股、處置股、市值。主動 ETF 持股設計上改走各投信官網 PCF，每家各寫一支 parser。
- **FinMind 只讀過文件，沒打過 API**，所有行為都待實測。

## Common sense

- 資料「存在」不等於「當時看得到」。回測的每個欄位都要問：T 日 08:55 前，這個值公開了嗎？
- 原始回應一定要存，否則抽檢重跑與回測重現都做不到。
