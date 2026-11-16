<!-- 原始研究報告，勿改內文；修正請另記於 交接文件.md -->
> **主題**：第一輪｜開源 LLM／多 agent 投資框架：架構、prompt 明確度、複雜度（讀 GitHub 原始碼）  
> **產出**：2026-09-30，Claude 子 agent 網路調查（WebSearch/WebFetch），未經人工逐條查證。【未驗證】【未實測】【估算】等標記沿用原文。  
> **索引**：見 [../交接文件.md](../交接文件.md)

---

## 開源 LLM 投資／交易 Agent 框架：設計、Prompt 明確度與複雜度（查核日 2026-09-30）

我直接讀了各 repo 的原始碼和 prompt 檔，不只看 README。Star 數是 GitHub API 當天的數字。**FinCon 沒有程式碼**：repo 只有 README，作者寫「plan to release the code within the next 3–4 months」（[FinCon](https://github.com/The-FinAI/FinCon)），所以不評分。

### 總表

| 專案 | ★ / 最後 push | Prompt 分數 | 複雜度 | 部位大小由誰決定 |
|---|---|---|---|---|
| TradingAgents | 109k / 2026-09-29 | 3 | 4 | LLM（自由文字） |
| ai-hedge-fund v2 | 63.8k / 09-26 | prompt 4，系統 5 | 4 | Python |
| Vibe-Trading（HKUDS，新） | 34.3k / 09-29 | 4 | 5 | LLM 建議，下單要 mandate |
| AI-Trader（HKUDS） | 22.6k / 06-11 | 2 | 3 | LLM 透過工具下單 |
| nofx（新） | 13k / 09-05 | 5 | 4 | LLM 決定，Go 程式強制夾限 |
| FinRobot | 8.1k / 09-28 | 5 | 4 | 不交易（研究報告） |
| ChatGPT Micro-Cap（現名 LLM-Trading-Lab） | 7.5k / 06-24 | 2（後期約 4） | 1 | LLM |
| AutoHedge | 6.2k / 05-11 | 2 | 2 | LLM（自由文字） |
| QuantAgent（現名 QuantHarness） | 2.9k / 08-18 | 4 | 3 | 無（只給方向） |
| FinMem | 962 / 2024-08 | 3 | 3 | 程式固定 ±1 股 |
| ContestTrade | 679 / 2025-12 | 4 | 4 | Python（依預測 Sharpe 配權重） |
| FinAgent（KDD'24） | 75 / 2024-08 | 3 | 4 | 程式 |

---

### 1. TradingAgents（Tauric Research）
- **宣稱**：多 agent 模擬交易公司，只做研究。README 寫「not intended as financial…advice」，沒有下單層（[README](https://github.com/TauricResearch/TradingAgents)）。
- **架構**：LangGraph 流程。四個分析師（market／sentiment／news／fundamentals）→ Bull 與 Bear 辯論 → Research Manager → Trader → 三位風險辯手（Aggressive／Conservative／Neutral）輪流發言 → Portfolio Manager。
  - 辯論輪數由程式計數控制，預設 `max_debate_rounds: 1`（[conditional_logic.py](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/graph/conditional_logic.py)、[default_config.py](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/default_config.py)）。
  - 記憶：每次決策寫進 memory log，之後結算相對 SPY 的 alpha，再由 LLM 寫 2–4 句反思，注入 PM prompt（[reflection.py](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/memory/reflection.py)）。
- **Prompt 摘錄**：
  - Bull：「You are a Bull Analyst advocating for investing… build a strong, evidence-based case」（[bull_researcher.py](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/agents/researchers/bull_researcher.py)）
  - PM：「conflict alone is not a reason to Hold. Commit to the stronger case, sized by how decisively it wins」，搭配 5 級評等的 Pydantic schema（[portfolio_manager.py](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/agents/managers/portfolio_manager.py)）
- **評 3 分**：有結構化輸出，但 Trader 的 `position_sizing` 型別是 `str | None`，完全交給 LLM；沒有任何數值上限（[trader.py](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/agents/trader/trader.py)）。
- **複雜度 4**：約 12 個 agent，加上工具、記憶、回測網格。沒有執行層，也沒有確定性的風控引擎。
- **績效**：
  - 論文只測 2024-01 到 03 共 3 個月，AAPL 報酬 26.62%、Sharpe 8.21。作者自己承認每次預測要「11 LLM calls & 20+ tool calls」，高 Sharpe 是因為那段期間很少回檔（[arXiv 2412.20138](https://arxiv.org/html/2412.20138)）。
  - 內建 backtest 明寫「It is not a portfolio simulator」，所以沒有成本、沒有成交模型（[backtest.py](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/backtest.py)）。
  - README 承認新聞和社群資料「still reflect now」，也就是回測時會看到「現在」的內容，有前視偏差。

### 2. ai-hedge-fund（virattt）
- **宣稱**：教育用 PoC，「the system does not actually make any trades」（[README](https://github.com/virattt/ai-hedge-fund)）。
- **架構**：2026 年 8 月的 v2 整個重寫成量化框架。
  - 流程：persona 的 LLM 只輸出 Signal → Python 依權重混合 → 風險夾限 → 模擬 broker 在下一個收盤價成交。
  - Mandate 是 YAML 設定，例如 `max_position_pct: 0.25`、`max_gross_exposure: 1.0`（[example.yaml](https://github.com/virattt/ai-hedge-fund/blob/main/hedge_fund/fund/example.yaml)）。
- **Prompt 摘錄**（Buffett）：六步 checklist 加信心分級，並要求「Treat the most recent filing date shown as the present day… Do not invent numbers」，輸出 JSON（[buffett.py](https://github.com/virattt/ai-hedge-fund/blob/main/hedge_fund/signals/buffett.py)）。
- **確定性部分**：[limits.py](https://github.com/virattt/ai-hedge-fund/blob/main/hedge_fund/risk/limits.py) 寫明「the LLM's influence over the book ends at the Signal, and no clamp is ever negotiable」。
- **舊版 v1**（2025-09 快照）：
  - 各 persona 先用 Python 門檻計分，例如 FCF yield ≥15% 加 4 分（[michael_burry.py](https://github.com/virattt/ai-hedge-fund/blob/f3fd72ae5795fcd5ea73ab2a95bb89c614256e32/src/agents/michael_burry.py)）。
  - 風險管理用波動度加相關性算出上限，PM 只能在允許範圍內選：「Pick one allowed action… quantity ≤ the max. No cash or margin math」（[portfolio_manager.py](https://github.com/virattt/ai-hedge-fund/blob/f3fd72ae5795fcd5ea73ab2a95bb89c614256e32/src/agents/portfolio_manager.py)）。
- **評分**：prompt 4 分，整個系統 5 分。複雜度 4。
- **驗證**：回測時用「blind」prompt，隱藏 ticker、產業和日期，降低模型憑記憶作答。這是這批專案中對 LLM 記憶污染最認真處理的一個。沒有公布績效數字。

### 3. FinRobot（AI4Finance）
- **宣稱**：V2 桌面版是正式產品，做股票研究報告，不下單（[README](https://github.com/AI4Finance-Foundation/FinRobot)）。
- **架構**：
  - Lead Agent 串 Data → Analysis → Modeling → Synthesis → Report，再接 Bull ↔ Bear → Judge。
  - 另有 32 個純 Python 運算子（DCF、LBO 等）、7 個資料源，程式碼約 184k 行。
- **Prompt 摘錄**：
  - Bull：「You may not write any number yourself — to cite a number, cite its evidence_id」（[bull_agent.md](https://github.com/AI4Finance-Foundation/FinRobot/blob/master/finrobot_desktop/finrobot/engine/agents/instructions/bull_agent.md)）
  - Modeling：「every number is produced by the deterministic compute layer」（[modeling_agent.md](https://github.com/AI4Finance-Foundation/FinRobot/blob/master/finrobot_desktop/finrobot/engine/agents/instructions/modeling_agent.md)）
  - Judge 被強制表態：「There is no "review" / "abstain" option」（[judge_agent.md](https://github.com/AI4Finance-Foundation/FinRobot/blob/master/finrobot_desktop/finrobot/engine/agents/instructions/judge_agent.md)）
- **評 5 分**：數字全部綁定證據 ID，另有驗證層檢查。複雜度 4（沒有執行層）。沒有交易績效。

### 4. AutoHedge（Swarm Corp）
- **宣稱**：README 寫「Full autonomous trading on Solana」（[README](https://github.com/The-Swarm-Corporation/AutoHedge)）。
- **架構**：Director 用 handoff 分派給 Sentiment／Quant／Risk／Execution 四個 agent，都是 `max_loops=1`。
  - 只有 Sentiment 接了工具（exa_search）。
  - Execution Agent 沒有接任何工具，只輸出文字訂單。Jupiter 下單工具只存在於 [tools_registry.py](https://github.com/The-Swarm-Corporation/AutoHedge/blob/main/autohedge/tools/tools_registry.py)，主流程沒有用到（[workers.py](https://github.com/The-Swarm-Corporation/AutoHedge/blob/main/autohedge/workers.py)）。
- **Prompt 摘錄**：Quant agent 被要求「Calculate risk metrics such as Value-at-Risk (VaR)… and Greeks」，但手上沒有任何計算工具，等於叫 LLM 編數字（[prompts.py](https://github.com/The-Swarm-Corporation/AutoHedge/blob/main/autohedge/prompts.py)）。
- **評 2 分**，複雜度 2。README 的宣稱和程式碼對不上。

### 5. FinMem 與 FinAgent（學術）
- **FinMem**：單一 agent，記憶分短／中／長／反思四層，用指數衰減計分。
  - 動作固定 ±1 股（[agent.py](https://github.com/pipiku915/FinMem-LLM-StockTrading/blob/main/puppy/agent.py)）。
  - Prompt：「When cumulative return is positive or zero, you are a risk-seeking investor」（[prompts.py](https://github.com/pipiku915/FinMem-LLM-StockTrading/blob/main/puppy/prompts.py)）。
  - **前視偏差**：預設測試期是 TSLA 2022-06-30 到 10-11，但 persona 字串寫著「From year 2021 to 2022 September, Tesla's continued growth…」，把事後資訊寫進了角色設定（[tsla_gpt_config.toml](https://github.com/pipiku915/FinMem-LLM-StockTrading/blob/main/config/tsla_gpt_config.toml)）。
- **FinAgent**：把 MACD、KDJ 等規則策略的訊號餵給 LLM，搭配 K 線圖、兩層反思，輸出 XML 格式的 BUY/SELL（[decision_strategy_trading.html](https://github.com/DVampire/FinAgent/blob/main/res/prompts/module/trading/decision_strategy_trading.html)）。論文宣稱在某資料集報酬 92.27%（[arXiv 2402.18485](https://arxiv.org/abs/2402.18485)）。

### 6. AI-Trader（HKUDS）
- **v1（2025-10/11）**：「Zero human input」競技場。每個模型各拿 $10k 交易 NASDAQ-100，用 MCP 工具加歷史重播，宣稱「Anti-Look-Ahead」。
  - Prompt 很鬆：「Your long-term goal is to maximize returns… You don't need to request user permission」（[agent_prompt.py](https://github.com/HKUDS/AI-Trader/blob/81d570bb5009bf1346583fc3ec72a3dc0daa5b37/prompts/agent_prompt.py)）。沒有風控模組。
- **2026 年**：已轉型成讓外部 agent 註冊的交易／跟單平台，Polymarket 部分是紙上交易（[README](https://github.com/HKUDS/AI-Trader)）。
- 評 2 分，複雜度 3。

### 7. ContestTrade
- **架構**：兩階段內部競賽。
  - 資料 agent 產出「文字因子」。
  - 研究 agent 依各自的「trading belief」提出方案。
  - LLM 評審只准扣分：「Starting from 100 points, only deduct points」（[research_signal_judger.py](https://github.com/FinStep-AI/ContestTrade/blob/main/contest_trade/contest/researcher/research_signal_judger.py)）。
  - LightGBM 預測各 agent 的 Sharpe，只有 Sharpe > 0 的 agent 按比例分配權重，這一步是確定性程式（[research_weight_optimizer.py](https://github.com/FinStep-AI/ContestTrade/blob/main/contest_trade/contest/researcher/research_weight_optimizer.py)）。
- 評 4 分，複雜度 4。論文只做 A 股回測，摘要沒給數字（[arXiv 2508.00554](https://arxiv.org/abs/2508.00554)）。

### 8. QuantAgent（現名 QuantHarness）
- **架構**：Indicator、Pattern（看圖）、Trend、Decision 四個 agent 串成 LangGraph。
- **Prompt 摘錄**：「⚠️ HOLD is prohibited」，並要求「risk-reward ratio between 1.2 and 1.8」（[decision_agent.py](https://github.com/Y-Research-SBU/QuantHarness/blob/main/decision_agent.py)）。
- 評 4 分，複雜度 3。規則雖明確，但只輸出方向，沒有部位與執行。論文只宣稱「predictive accuracy」（[arXiv 2509.09995](https://arxiv.org/abs/2509.09995)）。

### 9. ChatGPT Micro-Cap Experiment
- **原始 prompt**：「You have full control over position sizing, risk management, stop-loss placement」，由人工手動下單。
- **結果**：6 個月最大回撤 −50.33%，績效落後 Russell 2000 和 S&P 500（[evaluation_report.md](https://github.com/LuckyOne7777/LLM-Trading-Lab/blob/main/Experiments/chatgpt_micro-cap/evaluation/evaluation_report.md)）。
- **矛盾**：README 說是「live real-money」，評估報告標題卻寫「Paper Trading Study」。
- **後續**：multi_model_ipo 實驗的 prompt 改成硬約束，例如「Minimum market cap: $200M」（[daily_prompt.py](https://github.com/LuckyOne7777/LLM-Trading-Lab/blob/main/Experiments/multi_model_ipo/prompts/daily_prompt.py)）。

### 10. 2025–2026 值得注意的新專案
- **Vibe-Trading**：
  - 約 30 種 swarm DAG 預設、skills 函式庫、回測引擎，接 18 家 broker；實盤下單需要 mandate，也就是人工授權。
  - Prompt 要求「Every key number must be explicit」（[investment_committee.yaml](https://github.com/HKUDS/Vibe-Trading/blob/main/agent/src/swarm/presets/investment_committee.yaml)）。
  - [grounding.py](https://github.com/HKUDS/Vibe-Trading/blob/main/agent/src/swarm/grounding.py) 先抓好真實價格，防止模型從訓練資料憑記憶報價。
- **nofx**：
  - 加密貨幣實盤。Prompt 從設定檔動態產生數值約束，例如「Max margin usage: ≤%.0f%%」「exactly %dx」（[engine_prompt.go](https://github.com/NoFxAiOS/nofx/blob/dev/kernel/engine_prompt.go)）。
  - Go 程式的強制規則：獲利超過 5% 後回吐 40% 就自動平倉（[auto_trader_risk.go](https://github.com/NoFxAiOS/nofx/blob/dev/trader/auto_trader_risk.go)）。
  - README 寫「clamps every order to hard risk limits the model cannot override」。
- **TradingAgents-CN**（32k★）是 TradingAgents 的中文 A 股分支，架構相同。

---

## 跨專案綜合

**常見設計模式**
1. **組織圖角色扮演**：分析師 → 多空辯論 → 交易員 → 風控 → PM。代表是 TradingAgents、Vibe-Trading、FinRobot。
2. **Persona 集成 + 程式聚合**：ai-hedge-fund。
3. **單一 agent + 分層記憶與反思**：FinMem、FinAgent。
4. **競賽／篩選**：ContestTrade。
5. **競技場式評測**：AI-Trader v1、nofx 排行榜、Micro-Cap。

**真正的邏輯放在哪裡**：趨勢很明確，數字和部位正從 LLM 移回程式碼。
- 成熟的專案（ai-hedge-fund v2、FinRobot V2、nofx、ContestTrade）把 LLM 限縮成訊號或論述產生器；部位大小、風險夾限、數值計算都由確定性程式負責。
- TradingAgents 和 AutoHedge 仍讓 LLM 用自由文字決定部位大小和停損，執行前也沒有任何程式驗證。

**典型弱點**
- **Persona prompt 空泛**：例如 AutoHedge 叫 LLM「計算 VaR／Greeks」卻不給工具，得到的是編出來的數字。
- **辯論成本高但不嚴謹**：每次決策要 11 次以上 LLM 呼叫，辯論結果最後只變成一個評等，沒有校準；還常「禁止 HOLD」，強迫表態。
- **回測太短、挑時段**：3 個月、單一股票、Sharpe 8.21。
- **沒有交易成本與成交模型**：TradingAgents 明言它的 backtest 不是投組模擬器。
- **前視偏差與模型記憶污染**：FinMem 的 persona 寫進事後資訊；新聞源回傳的是「現在」的內容。只有 ai-hedge-fund 用 blind prompt 正面處理。
- **不可重現**：溫度、模型版本、Web UI 互動都會變動。
- **README 宣稱與程式碼不符**：AutoHedge 的 Solana 自動交易、Micro-Cap 的 live／paper 說法。
