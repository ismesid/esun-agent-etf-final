# 錄影講稿（期末報告）

> 由 `deck/make_script.py` 從 `deck/notes.json` 產生，不要手改；改講稿請改 `deck/build_deck.js`。
> **共 546 字**（每分鐘 145 字約 3 分 46 秒，加換頁約 4 分 1 秒）。錄完實測不超過 4 分鐘。
> 故事線：贏不了下跌的市場，能不能少輸？理解（E1）→ 預測（E2）→ 分散（E5）→ 管理（E3）→ 持有（E4）→ 重播真實比賽 → 反思。講稿刻意口語（we're、didn't），照唸即可，不用改成正式句。
> 每頁「關鍵數字」口頭一定要講到；名次 89 是估計、閘門是事後設計的個案，口頭也要這樣說。

### 1. 封面（目標約 3 秒）

> Hi, we're Team 07. The market fell hard during the contest, so our final question was: can we at least lose less?

<sub>22 字</sub>

### 2. 概覽：比賽、資料、前處理、前兩次報告（目標約 12 秒）

> Quick recap. Each team gets a billion virtual dollars, 150 Taiwan stocks and 24 trading days, ranked only by return, with no human touching the trades. Progress one narrowed 271 factors to four; progress two found we were just losing with the market, and the AI never stepped in.

**關鍵數字**：150 檔、24 天、只看報酬、不得人為介入；271 → 4 因子

<sub>49 字</sub>

### 3. 最終成績（排行榜截圖、未進複賽）（目標約 15 秒）

> We ended at minus 15.52 percent, 117th out of 346, so we didn't reach the semifinal. Our benchmark lost 15.62, so we basically moved with the market. Even the leader lost about eight percent. But if the safety gate we built afterwards had been on from day one, we'd have finished around 89th. I'll show how later.

**關鍵數字**：−15.52%、第 117 / 346 名、未進複賽；E0 −15.62%；第一名 −8.39%；加安全閘門重播約第 89 名（−14.25%）

<sub>57 字</sub>

### 4. 期末問題：能不能少輸？（目標約 15 秒）

> Looking back, we'd focused on picking stocks that rise, but the contest was decided by how much we fell. So we measured down-capture: how much we lose compared with the benchmark on down days. Lower is better.

**關鍵數字**：下跌捕獲率 C⁻ = 我們的跌幅 ÷ 基準跌幅（越低越好）

<sub>37 字</sub>

### 5. E1 理解：哪些因子避開下跌（目標約 20 秒）

> First we asked which factors hold up in a falling market. Dividend yield does. Foreign holding looked risky at first, but after we controlled for size and beta the effect mostly went away, so it was probably confounding. The clearest warning signs were beta and volatility.

**關鍵數字**：股利殖利率 0.122；外資持股 −0.099 → −0.004（干擾因子）；β −0.343、60 日波動 −0.273

<sub>46 字</sub>

### 6. E2 預測：市場壓力能不能預警（目標約 18 秒）

> Next, could we see a fall coming? A market stress score beat a plain volatility forecast in only one of three periods. Margin debt looked great in 2026, but on just 163 days and never before.

**關鍵數字**：三期只有一期有用；融資 2026 +20.5 只有 163 天

<sub>36 字</sub>

### 7. E5 分散：22 檔在大漲大跌日像 2 檔（目標約 20 秒）

> Our teammate then checked diversification. On big market days our 22 stocks moved like about two independent stocks, against twelve on normal days. Partly that's how those days are picked, but the number of stocks says little about protection then.

**關鍵數字**：大漲大跌日約 2 檔（1.7／2.0），平常日 12.3；部分是機械性的

<sub>40 字</sub>

### 8. E3 管理（主檢定）：安全閘門（目標約 35 秒）

> Then the main test, frozen before we opened 2026 and run once. P1 is a safety gate: don't add to the 20 percent least-safe stocks. P2 drops foreign holding. Both lowered down-capture everywhere, but P2 mostly sits closer to cash and costs two and a half points a season. The gate does better, yet in 2026 it beat F4 in only three of seven seasons.

**關鍵數字**：2026 P1 ΔC⁻ 0.119；7 季全降、報酬只贏 3 季；P2 每季 −2.5 點

<sub>65 字</sub>

### 9. E4 持有 vs 每日重算（目標約 12 秒）

> We also tried simply holding the opening portfolio instead of rebalancing every day. There was no consistent advantage, and in 2026 it was slightly worse, about half a point a season.

**關鍵數字**：+0.01、+0.14、−0.54 點／季（2026 略差）

<sub>31 字</sub>

### 10. 重播真實比賽：加閘門（目標約 30 秒）

> Finally, we replayed the real contest. First we made sure our engine could rebuild all fifteen archived order sets, and it did. Then we switched on the gate from day one, fixed before the run. The fund would have ended at minus 14.25 instead of 15.60.

**關鍵數字**：15 天委託全部重現；−15.60% → −14.25%（+1.35 點）；閘門是看過崩跌後才設計的，只是個案

<sub>46 字</sub>

### 11. 1.35 點從哪來、24 日對照與名次（目標約 25 秒）

> Most of the gain came from two blocked stocks, mainly Unimicron, which then fell 40 percent; moving that money elsewhere gave back 1.4 points. A plain exposure cut would give about 1.22 of it, and only 5 of 50 past seasons gained this much. We'd be around 89th, still far from the semifinal.

**關鍵數字**：欣興跌 40%；1.35 中約 1.22 單純降曝險就能得到（對照，不是閘門的機制；閘門其實持股略多）；開發 50 季只有 5 季 ≥1.35；約第 89 名（估計）

<sub>53 字</sub>

### 12. 反思：最佳方法與三個教訓（目標約 25 秒）

> Looking back, the best result was F4 plus the safety gate, mainly because it stopped buying the stocks that fall hardest. Next time we'd judge models on the full trading result, watch for confounders, and check early whether the AI can ever act. And we threw away skewness for only saying what to avoid, which turned out to be what helped.

**關鍵數字**：最佳：F4＋安全閘門；四件會改的事；曾因「只能避開」丟掉偏態訊號，最後有用的正是避開危險股

<sub>61 字</sub>

### 13. 結尾（目標約 5 秒）

> Thanks for listening.

<sub>3 字</sub>
