# 錄影講稿（期末報告）

> 由 `deck/make_script.py` 從 `deck/notes.json` 產生，不要手改；改講稿請改 `deck/build_deck.js`。
> **共 526 字**（每分鐘 145 字約 3 分 38 秒，加換頁約 3 分 53 秒）。錄完實測不超過 4 分鐘。
> 故事線：贏不了下跌的市場，能不能少輸？理解（E1）→ 預測（E2）→ 分散（E5）→ 管理（E3）→ 持有（E4）→ 重播真實比賽 → 反思。
> 每頁「關鍵數字」口頭一定要講到；名次 89 是估計、閘門是事後設計的個案，口頭也要這樣說。

### 1. 封面（目標約 3 秒）

> Hi, we are Team 07. Our question: if we cannot beat a falling market, can we lose less?

<sub>18 字</sub>

### 2. 概覽：比賽、資料、前處理、前兩次報告（目標約 12 秒）

> The contest: one billion virtual dollars, 150 Taiwan stocks, 24 trading days, ranked only by return, with no human trading decisions. Progress one cut 271 factors to four; progress two found we lost like the market, and the AI never acted.

**關鍵數字**：150 檔、24 天、只看報酬、不得人為介入；271 → 4 因子

<sub>41 字</sub>

### 3. 最終成績（排行榜截圖、未進複賽）（目標約 15 秒）

> Our final result: minus 15.52 percent, 117th of 346 teams, so we did not reach the semifinal. Our benchmark lost 15.62: we did almost exactly what the market did. Even the leader lost eight percent.

**關鍵數字**：−15.52%、第 117 / 346 名、未進複賽；E0 −15.62%；第一名 −8.39%

<sub>35 字</sub>

### 4. 期末問題：能不能少輸？（目標約 15 秒）

> Progress two showed we had optimised which stocks rise, but the contest was decided by how much we fell. So we measure down-capture: our loss divided by the benchmark's loss on falling days. Lower is better.

**關鍵數字**：下跌捕獲率 C⁻ = 我們的跌幅 ÷ 基準跌幅（越低越好）

<sub>36 字</sub>

### 5. E1 理解：哪些因子避開下跌（目標約 20 秒）

> First, understand. For each factor: does it pick winners, and does it avoid drawdowns? Dividend yield is defensive. Foreign holding looked dangerous in falls, but after controlling size and beta the link mostly disappears, which points to confounding. Beta and volatility are the strongest warning signs.

**關鍵數字**：股利殖利率 0.122；外資持股 −0.099 → −0.004（干擾因子）；β −0.343、60 日波動 −0.273

<sub>46 字</sub>

### 6. E2 預測：市場壓力能不能預警（目標約 18 秒）

> Second, predict. Can market stress before a season forecast its downside better than volatility alone? Only in one of three periods. Margin debt jumps in 2026, but on only 163 days and nowhere earlier. We found no stable warning.

**關鍵數字**：三期只有一期有用；融資 2026 +20.5 只有 163 天

<sub>39 字</sub>

### 7. E5 分散：22 檔在大漲大跌日像 2 檔（目標約 20 秒）

> Third, diversify, our teammate's analysis. On big-move days our 22 stocks behave like about two independent stocks, against twelve on normal days. Part of that is mechanical, but in a crash what you hold matters more than how many.

**關鍵數字**：大漲大跌日約 2 檔（1.7／2.0），平常日 12.3；部分是機械性的

<sub>39 字</sub>

### 8. E3 管理（主檢定）：安全閘門（目標約 35 秒）

> Fourth, manage: our main test, frozen before 2026 was opened, and run once. P1, a safety gate: never add to the twenty percent least-safe stocks. P2: drop foreign holding. Both cut down-capture in every period. But P2 just slides toward cash and costs 2.5 points a season, while the gate avoids more downside than upside. Yet in 2026 it lowered down-capture in all seven seasons but beat F4 in only three.

**關鍵數字**：2026 P1 ΔC⁻ 0.119；7 季全降、報酬只贏 3 季；P2 每季 −2.5 點

<sub>71 字</sub>

### 9. E4 持有 vs 每日重算（目標約 12 秒）

> Fifth, should we simply hold the opening portfolio instead of rebalancing daily? No consistent advantage: plus 0.01, plus 0.14, and in 2026 minus 0.54 points a season, marginally worse.

**關鍵數字**：+0.01、+0.14、−0.54 點／季（2026 略差）

<sub>29 字</sub>

### 10. 重播真實比賽：加閘門（目標約 30 秒）

> Finally, we replayed the real contest. Our engine rebuilt all fifteen archived order sets exactly, ending at minus 15.60 against 15.52 on the leaderboard. Then we added the gate from day one, frozen before a single run. The fund ends at minus 14.25: 1.35 points better.

**關鍵數字**：15 天委託全部重現；−15.60% → −14.25%（+1.35 點）；閘門是事後設計的個案

<sub>46 字</sub>

### 11. 1.35 點從哪來、運氣與名次（目標約 25 秒）

> Where did the 1.35 come from? Two blocked stocks, mainly Unimicron, which then fell forty percent. Money moved elsewhere gave back 1.4. A plain exposure cut would give 1.22 of the 1.35. The gain sits at the 92nd percentile of past seasons. With the gate we would rank about 89th, still far from the semifinal.

**關鍵數字**：欣興跌 40%；1.35 中約 1.22 單純降曝險就能得到（診斷對照，不是閘門的機制；閘門其實持股略多）；第 92 百分位；約第 89 名（估計）

<sub>55 字</sub>

### 12. 反思：最佳方法與三個教訓（目標約 25 秒）

> Our reflection. The best method was F4 with the safety gate, mostly because it holds less of what falls hardest. Three lessons. A better ranking model is not a better portfolio. Look for confounders before acting. And before deploying an AI agent, check it will ever be allowed to act. Ironically, we once dropped a signal that only told us what to avoid; avoiding danger is what finally paid.

**關鍵數字**：最佳：F4＋安全閘門；三個教訓；曾因「只能避開」丟掉偏態訊號，最後有用的正是避開危險股

<sub>69 字</sub>

### 13. 結尾（目標約 5 秒）

> Thank you.

<sub>2 字</sub>
