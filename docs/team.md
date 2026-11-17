# 團隊分工與貢獻

> 依舊 repo [TyrannosaurusR/DataMiningFinalProject2026](https://github.com/TyrannosaurusR/DataMiningFinalProject2026) 的 commit 紀錄整理（全部分支）。
> 成員先用 GitHub 帳號表示，之後需要時再補本名。gracee1109 與 許家炘 是同一人；guaisme 是 Joyce。分工摘要是從 commit 訊息歸納的，**請各成員確認後修正**。

## 成員與分工

| GitHub 帳號 | 負責 | 主要成果在本 repo 的位置 |
|---|---|---|
| TyrannosaurusR | ETF 主題調查、文獻與資料源調查、整體架構與分工規劃；圖探勘（供應鏈圖譜）；λ2 策略檢驗、風險旗標檢驗；系統整合、接手修正 remediation_v1；事件層（AI 決策 A／B 層，與 guaisme 共同）；自動排程送件、儀表板、週報；比賽期間維運；AI 全權選股支線（組 B）的規劃與月營收方向檢定；第一次期中報告 | `research/05_graph_mining/`、`research/06_risk_flags/`、`research/07_literature_survey/`、`research/01_factor_screening/策略檢驗/`、`competition/`（事件層 `src/events/`、`ops/`）、`docs/` |
| gracee1109（＝許家炘） | 文字探勘：新聞收集、事件分類、月營收與 MOPS 重大訊息事件、事件研究、Gemini 與關鍵字規則評測、注意／處置風險旗標 | `research/04_text_mining/` |
| guaisme（＝Joyce） | 因子庫與篩選漏斗（237 個候選因子 → F4）；早期 MVP；remediation_v1：V3 因子系統修復（Phase 0–5）、每日決策管線與 D-Plan v4.3（Phase 6–8）、Claude 文字層；事件層（與 TyrannosaurusR 共同） | `research/01_factor_screening/funnel/`、`prototypes/joyce_mvp/`、`competition/`（引擎、每日管線、`reports/`、`outputs/p0`–`p8`、事件層 `src/events/`） |
| Linda Lin | 早期多 Agent ETF 決策原型；V3 系統審查的第二意見（10/17）；模型實驗 P9–P12（機器學習挑因子／打分、近期加權、換手控制、LightGBM 交易時機疊加、激進程度分析）；賽後回測與 AI 決策分析 | `prototypes/linda_idea/`、`research/08_v3_second_opinion/`、`research/03_model_experiments/`、`analysis/` |

### 待確認

- **事件層**（`competition/src/events/`）：guaisme 與 TyrannosaurusR 共同完成，兩人各自負責的部分待確認。
- 因子漏斗的程式不在舊 repo 的 commit 紀錄裡（從本機複製），所以下面的 commit 表沒有這部分。

## commit 紀錄


### TyrannosaurusR

| 日期 | commit | 內容 |
|---|---|---|
| 2026-10-11 | [596cc59](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/596cc598c21839ee85eb7a800a717b918b9d5cc4) | 新增 TZZ：主題調查、因子漏斗設計、架構圖與甘特圖 |
| 2026-10-11 | [ba10e39](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/ba10e399e328e07b6b63f536b506b38cc71e4fd9) | ETF 主題拍板：擴大為 104 家，不設主題占比下限 |
| 2026-10-12 | [e9464bb](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/e9464bb34f1633b26bd8efc6ef7447f8b631fde3) | 新增 joyce's mvp：Joyce 的 MVP 快照放進根目錄 |
| 2026-10-15 | [e1a38e4](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/e1a38e4f0350853bafe3705953687bd8ae085527) | 新增 因子篩選改善方向：給因子篩選組的審查與建議 |
| 2026-10-15 | [b56b8f5](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/b56b8f51b6757ddf704b25f4325a4265dcc8a03d) | 新增 system：整合系統空殼（契約、每日管線、D-Plan v4.3 驗證） |
| 2026-10-15 | [a50b7b3](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/a50b7b379d800b0c18eb1a7e95de55d8d1f306a5) | 新增 research/30：隊友資料與系統整合盤點 |
| 2026-10-18 | [4b67601](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/4b6760171aa55384252444c8d4dc1376da580f78) | Merge origin/main into system-skeleton（拉隊友 text_mining 與 remediation_v1） |
| 2026-10-18 | [bd660df](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/bd660df465278400b831a7b2b14ce77c9295a182) | 新增 給guaisme的AI_資料交接與整合需求：打包輸入檔、雜湊比對、整合評估問題 |
| 2026-10-20 | [f358caa](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/f358caa4b97151a1002af25eef1bac3a7f4bf09a) | 整理前回復點：系統建置、策略檢驗、圖探勘、10/20 影子演練與交付文件 |
| 2026-10-20 | [c6f27b3](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/c6f27b3918f3437e5ca814b09d6881b44d78af0f) | 專案整理：研究、舊文件與早期版本搬進 archive/（保留相對層級） |
| 2026-10-20 | [7572b51](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/7572b51fc05d6783912c7886e77948d3e36fe968) | remediation_v1 接手修正：稽核 #1 #3 #4 #5 #7 #8、D4 換資料來源，release rv1:ea57e336cbe8 |
| 2026-10-20 | [a4fbe7d](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/a4fbe7ddcae6b2898e3b38e52a41b6079ca44dc6) | 第一階段 AI 寫判斷、模擬帳本與儀表板、我方繳交資料，release rv1:805bb0026918 |
| 2026-10-22 | [2a63f91](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/2a63f9139cccfd0819e4d361b2e2c045adb2b4bb) | 方案 A 注意／處置只揭露、儀表板自動更新，release rv1:88796f0393d3 |
| 2026-10-22 | [4facda1](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/4facda167bbfa06b9ed428e6a886823c9578ffc0) | 給 guaisme 事件層交接、10/23 演練與儀表板，第二階段半成品存檔 |
| 2026-10-27 | [0d04515](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/0d0451536cb8ba66a1628a22fe27bc1dc80037fb) | 比賽上線：自動排程送件、事件層 A＋B 參與決策、網頁儀表板，release rv1:247f55e8232d |
| 2026-10-29 | [0ee27fd](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/0ee27fd95af6a7e211d1389e4e820300bf844fc2) | 10/27–10/29 送件紀錄、儀表板排名卡更新，新增期中簡報內容整理 |
| 2026-11-17 | [a8e84f9](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/a8e84f9ef16a7efb5dc239449c34ca73dd3e782f) | Claude 呼叫改走 Claude Code CLI 訂閱額度，release rv1:8228e1d6ee2b |
| 2026-11-17 | [d7e397d](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/d7e397deea48ca9910b8909e907e6f8463c378df) | 10/30–11/17 送件紀錄、週報腳本、AI 支線交接與期中報告 |

### gracee1109

| 日期 | commit | 內容 |
|---|---|---|
| 2026-10-14 | [aaf8114](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/aaf8114f57ea66edddf62e2eeb4f570abffa7cea) | Create grace.text_mining |
| 2026-10-15 | [3816330](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/38163303468b2aa9594668ef11382822d237d589) | 新增文字探勘 text_mining |
| 2026-10-15 | [6bdb939](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/6bdb9392202cc90128e34746d9763d2711652c56) | 移除誤建的 grace.text_mining |
| 2026-10-15 | [cd943cc](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/cd943cca3b51c36ab9257e51b818daeb5f82b906) | Update README.md |
| 2026-10-16 | [d432618](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/d4326183a27360b085ec6311355c6fd03c24001e) | text_mining: FinMind 時間改為 UTC、fetch_prices 可續抓 |
| 2026-10-16 | [db5c0f8](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/db5c0f845284c8fcb88f9923b89b60fcf3ba785a) | text_mining: 新增 CLAUDE.md 工作脈絡 |
| 2026-10-16 | [d576930](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/d576930461345d2b8de8a1795856a5290b8732e4) | text_mining: 修正同一營收公告拆成多事件、別家公司數字誤植、標記樣本內因子 |
| 2026-10-16 | [9aaf556](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/9aaf556505e74e5062d1c059463d69625014e6e2) | text_mining: fetch_prices 加 --update（只補新日期）；只有 402/429 算額度用完，其他錯誤記錄後跳過 |
| 2026-10-16 | [1cc27c8](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/1cc27c80314069e859ca640333afa766034f6788) | text_mining: event_id 改為穩定 ID（股票_類型_期間 或 首個可交易日），不因後續文章改變 |
| 2026-10-16 | [758b550](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/758b55083e4b1da44b7889866e659d3b02199f5c) | text_mining: README 收集日統一為每月 1–11 日 |
| 2026-10-16 | [968c617](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/968c6179bebcac508d1d5cc1581676b1908fbac2) | text_mining: 公司別名表（南亞/南亞科、世界先進、省略字、-KY），新增 check_mentions.py |
| 2026-10-16 | [d1749c6](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/d1749c6da687ff71d23e0d08543428e7cf05cab8) | text_mining: 更新 CLAUDE.md 進度 |
| 2026-10-16 | [07b21e7](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/07b21e71a6eaf61f77c2243e95ddf21daa9e4eca) | text_mining: 新增 daily_run.py（每天早上一鍵產生因子，失敗輸出全 0 檔） |
| 2026-10-16 | [e381d71](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/e381d71cb28609c4faf375a955715416e0399ee2) | text_mining: collect_news 網路中斷時等待重試同一組，不再跳過 |
| 2026-10-16 | [5188a6b](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/5188a6bc438b1bcd8a1efdd04ec65bd1288456bf) | text_mining: 新增 fetch_month_revenue.py（月營收 → revenue 事件，與新聞事件合併） |
| 2026-10-16 | [f9b728b](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/f9b728b27fbd0ffa3a9e55b62c76a42047148cae) | text_mining: 世界(5347) 別名加上下文規則；記錄 1590、6548 無新聞 |
| 2026-10-16 | [50c9de6](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/50c9de6055f49a99ccc45577a03bd1c118428a66) | text_mining: 月營收事件日改為 create_time 下一交易日與次月 10 日後第一個交易日取較早 |
| 2026-10-16 | [314922b](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/314922b57bd909e542cfa474cdc855a501da310d) | text_mining: 新增 e_surprise 與 event_study --source；登記 trial 1–4 |
| 2026-10-16 | [af3dfba](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/af3dfba88fc631e279a5a1ada3ec80854f5ada6a) | text_mining: 修月營收期限順延、日曆前事件堆疊、新聞 YoY 正負號；trial 1、2 作廢 |
| 2026-10-17 | [0be7cfc](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/0be7cfc5b5bddca3f75c8c67b66b449d62a24ada) | text_mining: 填入 trial 2b、3、4 結果（皆不顯著）；daily_run 預設 G 改為 trial 2b |
| 2026-10-17 | [d140cf0](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/d140cf0b6331127858227f44f1b7c0e05f18ff6d) | text_mining: 新增 fetch_mops.py（MOPS 重大訊息 → 主旨分類 → 事件），預先登記 trial 6 |
| 2026-10-18 | [f50ecd2](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/f50ecd2245b1c313843b9290fe6a7a30e892a6d5) | text_mining: 新增 eval/（分層抽樣標註表、Gemini vs 關鍵字規則評測） |
| 2026-10-18 | [dffbd77](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/dffbd777442384044cab5576001292189328b43a) | text_mining: trial 6 結果（處置／注意通過門檻），新增 risk_flags.py 並接進 daily_run |
| 2026-10-18 | [5199733](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/51997333ebf3b82b76976a377d5bf34538337501) | text_mining: 移除誤加入的標註表 xlsx（含新聞標題），加入 .gitignore |

### 許家炘

| 日期 | commit | 內容 |
|---|---|---|
| 2026-10-14 | [aaf8114](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/aaf8114f57ea66edddf62e2eeb4f570abffa7cea) | Create grace.text_mining |
| 2026-10-15 | [cd943cc](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/cd943cca3b51c36ab9257e51b818daeb5f82b906) | Update README.md |

### guaisme

| 日期 | commit | 內容 |
|---|---|---|
| 2026-10-11 | [8fe2e04](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/8fe2e04862988e8c63749709cb5114d0c7915a60) | Add Joyce MVP snapshot from esun-agent-fund 3b94b8f |
| 2026-10-18 | [a1e110f](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/a1e110f473adb0507e7e31bf74b43e61f795531e) | Add remediation_v1: V3 factor remediation + daily D-Plan pipeline (release rv1:0ad5a164760d) |
| 2026-10-18 | [5d8a4ac](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/5d8a4ac0f754e7bc31fa7b751869d2bb4563b2ca) | remediation_v1: Claude 文字層修正、MOPS 上月營收、新 release |

### Linda Lin

| 日期 | commit | 內容 |
|---|---|---|
| 2026-10-11 | [d6cd05f](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/d6cd05fc3f0842ad907adfa95fd1cedec70b4582) | Initialize ETF MVP contracts and development records |
| 2026-10-11 | [7a49f49](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/7a49f4938b8dc3fcc2d8dca7cc85b024e1fbddb4) | Record private GitHub repository setup |
| 2026-10-11 | [4c72e04](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/4c72e0498997ea2a97090d5e0e737fe03da1a05f) | Rename repository with MVP suffix |
| 2026-10-11 | [9fd1127](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/9fd112739af0bdac8712036040b133ff6cb57869) | Add historical data adapters and daily/monthly CSV exports |
| 2026-10-11 | [72a885b](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/72a885bbd082676b230daca3f69371ec8d93ff23) | Add universe history downloads and coverage reports |
| 2026-10-11 | [3848134](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/3848134a0f0ad7719382797e0eb05ae43e27b62a) | Add calendar windows and raw-price factor analysis |
| 2026-10-11 | [4860f38](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/4860f380088b1c7668963956532dd784873b0ad5) | Fix GitHub documentation links to local cache |
| 2026-10-11 | [3637d9f](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/3637d9f24c2049fb297f3ab946a8e6ec4d92e782) | Add historical factor rankings and centralize documentation |
| 2026-10-11 | [89861c9](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/89861c9fc98822cc67dd08876c9a0fefa0749afe) | Add ETF agent workflow and isolated evaluation |
| 2026-10-11 | [a9b0393](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/a9b0393d00532f7b00dee0328056a867ecceedfb) | Reset repository to empty |
| 2026-10-11 | [2b58fb6](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/2b58fb6ef04cd6f69ca7041f63c06659785409a3) | Import Linda's idea into DataMiningFinalProject2026 |
| 2026-10-11 | [5f1810b](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/5f1810bf6f5eeaabcd5ac8a3d8b8f0df1e993c6c) | Keep Linda's idea inside its project folder |
| 2026-10-21 | [9deeb20](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/9deeb20f1b47ff606b1d97290224e8edf5f1157d) | remediation_v1: 凍結模型實驗計畫 v1 r3（不含彭博原漏斗 vs LightGBM） |
| 2026-10-21 | [1a39d2a](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/1a39d2acbac8b4ab7bdc4e3ff3e268a18e56c475) | remediation_v1: P9 模型實驗 v1 程式、檢驗紀錄與結果報告 |
| 2026-10-21 | [154811a](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/154811a0cadb8f85cea10a97c94698632ef8be59) | remediation_v1: 凍結模型實驗計畫 v2 r3（近期加權與換手控制） |
| 2026-10-21 | [556a32c](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/556a32c245ede4439f087e1c0c4d9cebd29f85fa) | remediation_v1: 凍結模型實驗計畫 v3 r3（LightGBM 交易時機疊加） |
| 2026-10-21 | [74f15ee](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/74f15ee7ccf632775dd6f286e9da8866df46fb23) | remediation_v1: 模型實驗 v2（近期加權、換手控制）、v3（交易時機疊加）與激進程度分析 |
| 2026-10-21 | [a89dacc](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/a89daccf10bee6755a01675e533a5c3876308d0e) | remediation_v1: v2／v3 檢驗紀錄、密封結果與激進程度分析輸出 |
| 2026-11-16 | [2169bd3](https://github.com/TyrannosaurusR/DataMiningFinalProject2026/commit/2169bd3442f27aadc242ea191991334502575764) | remediation_v1: P9／P11 作廢試驗 trial_1 的密封輸出（未開啟，僅留存紀錄） |
