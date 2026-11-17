# 09 AI 全權選股支線（組 B）與月營收研究員檢定

> 負責：TyrannosaurusR（由 Claude Code 協助實作）。期間 2026-11-08 ～ 11-17，在比賽系統之外另外進行，**沒有接上正式送件**。
> 來源：隊友 11/17 資料包的 `esun-agent-fund/ai_branch/`。這個資料夾不在任何 git repo 裡，所以舊 repo 沒有 commit 紀錄。檔案原樣複製，沒有修改。
> 規格與預先登記的判斷標準：[docs/handoffs/交接文件_AI支線_20261108.md](../../docs/handoffs/交接文件_AI支線_20261108.md) §2。
> **整理與檢驗放在 [analysis/progress_report_2/](../../analysis/progress_report_2/)**。

## 問了什麼

1. **組 B（AI 全權）**：把 AI 權限放到最大，讓 Claude 每天讀新聞、市場表和四因子排名，對 150 檔打分數，直接決定持股和權重。這樣能不能比四因子（F4）好？
2. **月營收研究員題**：Claude 讀新聞和營收序列，預測下個月營收比過去 12 個月好還是差。能不能比 F4 營收因子的方向（延續上月）更準？

**沒有重新訓練任何模型。** 提示詞在第一次呼叫前凍結，用 Claude Code CLI（`claude -p --tools ""`，不能上網）逐日呼叫。

## 結論：兩個都未通過

| 實驗 | 主要結果 | 報告 |
|---|---|---|
| 組 B | 回測 56 天（7/31–10/21）增量 IC +0.017（t 0.58，門檻 t ≥ 2）；比賽期 4 天 −0.18。報酬：回測 B +3.6%、F4 +6.0%；比賽期 B −11.8%、F4 −14.2%。換手 9 倍、成本 2.5% | [reports/verdict.md](reports/verdict.md) |
| 月營收題 | 582 個預測：Sonnet 命中 83.0%，「延續上月」81.1%，McNemar p = 0.111；引用成立 20/22，未達 95% | [revtest/reports/verdict.md](revtest/reports/verdict.md) |

## 檔案

| 位置 | 內容 |
|---|---|
| `PROGRESS.md` | 進度與續跑方式 |
| `common.py`、`market.py`、`market_public.py`、`news.py`、`build_inputs.py` | 組裝每天的輸入（只含決定日 22:00 以前的資料） |
| `run_cli.py`、`validate.py` | 呼叫 CLI、驗證輸出與引用 |
| `simulate.py`、`evaluate.py` | 模擬組合（用比賽版引擎）、計算 M1–M5 與判定 |
| `prompts/` | 組 B 的系統提示詞與輸出格式（凍結） |
| `tests/` | 防偷看、隔離、驗證測試 |
| `reports/` | 組 B 的結果 |
| `revtest/` | 月營收題：`PREREG.md`（預先登記）、`README.md`（偏離紀錄）、`FROZEN.sha256`、程式、`reports/` |
| `research/manager_behavior/` | 延伸研究：兩檔真實主動式 ETF（00980A、00981A）經理人的每日持股行為 |

## 不在 git 裡的（放本機 `data/`）

位置：`data/competition_live/esun-agent-fund_since20261015_20261117/esun-agent-fund/ai_branch/`

- `runs/`、`revtest/runs/`：每次呼叫 Claude 的完整輸入（含新聞原文）、CLI 完整回覆、修正後結果與雜湊。**有這些就能不呼叫 API 重現結果。**
- `cache/`、`revtest/cache/`：鉅亨網新聞（2026-06-28 ～ 11-08）、指數、外資、營收快取。
- `research/manager_behavior/raw/`、`docs/`：ETF 每日持股原始檔、公開說明書。

## 重現時注意

- 路徑寫死在 `common.py`：`D:\esun-agent-fund\examination\remediation_v1`。在別台電腦跑要改這裡。
- `run_cli.py`、`revtest/run.py` 遇到輸入雜湊相同的存檔就直接用，不重新呼叫。
