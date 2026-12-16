# Team 07 期末錄影講稿

> 英文共 440 字。以每分鐘 135 字估算，加上 15 秒換頁約 3 分 28 秒。實際錄影須短於 4 分鐘。
> 朗讀英文段落即可。中文是備查資料，時間為估計值。第 10 頁要說明名次是重播估計，閘門在賽後才設計。
> 講稿與簡報備忘稿共用 deck/build_deck.js。重建簡報後，執行 python make_script.py 更新本檔。

### 1. 封面（約 4 秒）

> Hi, we're Team Seven. Could we have lost less?

### 2. 概覽：比賽、資料、前處理、前兩次報告（約 16 秒）

> Our agent had 24 trading days to invest in 150 Taiwanese stocks. We rebuilt the stock list each July and checked when news became available. We narrowed 271 factors down to four. We called that strategy F4.

每隊 10 億元、150 檔、24 個交易日，全自動交易。271 個候選因子篩成 F4。

### 3. 最終成績（排行榜截圖、未進複賽）（約 12 秒）

> We lost 15.52 percent, almost the same as our benchmark. We finished 117th out of 346 teams and missed the semifinal. Even the winner lost over eight percent.

實盤 −15.52%，346 隊中排第 117，未進複賽。基準 E0 為 −15.62%，冠軍 −8.39%。

### 4. 期末問題：能不能少輸？（約 17 秒）

> We chose F4 for its average return, but we only got one season. Halfway through, we were falling with the market and missing part of the rebound. How much of the benchmark’s losses did we share? That’s downside capture.

只加總 E0 下跌那些天的報酬。下跌捕獲率越低，跟著基準跌的幅度越小。

### 5. E1 理解：哪些因子避開下跌（約 16 秒）

> Which stocks held up? Stocks with high dividend yields tended to fall less. Foreign ownership looked risky, but that pattern almost disappeared once we accounted for company size and market sensitivity. Volatile stocks tended to fall harder.

控制市值與市場 β 後，外資持股安全 IC 從 −0.099 變為 −0.004。市場 β 是 −0.343，閘門用下跌日 β（−0.247）與波動度（−0.273）。

### 6. E2 預測：市場壓力能不能預警（約 15 秒）

> Could we predict how bad the losses would be? Adding market stress to a volatility forecast helped only in 2025. Margin debt helped in 2026, but we saw nothing that strong in earlier years.

市場壓力只在 2025 年改善預測。2026 年加入融資變化，較已有波動度與壓力的模型提高 20.5 個百分點，163 個預測窗口彼此重疊。

### 7. E5 分散：22 檔在大漲大跌日像 2 檔（約 17 秒）

> We held 22 stocks. On quiet days, they gave us as much diversification as twelve independent stocks. On big up or down days, that dropped to about two. Picking days with big market moves partly explains the difference.

開發期等效獨立檔數在大跌日為 1.7、大漲日為 2.0，平常為 12.3。選取大波動日會影響結果。

### 8. E3 管理（主檢定）：安全閘門（約 28 秒）

> Our safety gate blocks purchases of the riskiest twenty percent of stocks, based on volatility and sensitivity to market drops. We froze the code and ran the 2026 evaluation once. The gate reduced downside capture in all seven seasons but beat F4’s return in only three. Dropping foreign ownership reduced downside capture even more, but cost nearly two and a half points per season.

2026 年 P1 下跌捕獲率降 0.119，7 季全降，報酬只贏 3 季。P2 每季少 2.49 點。

### 9. E4 持有 vs 每日重算（約 9 秒）

> Holding the opening portfolio didn’t help consistently. In 2026, it cost us half a point per season compared with daily updates.

持有相對每日更新，每季報酬差依序為 +0.01、+0.14、−0.54 點。

### 10. 重播真實比賽：加閘門（約 20 秒）

> Then we replayed the contest. Our simulator matched all fifteen archived order sets. With the gate, the simulated loss fell from 15.60 to 14.25 percent. That's a gain of 1.35 percentage points, good for roughly 89th place. We designed the gate after seeing the crash.

前 15 天委託全數重現，後 9 天補抓資料。重播 −15.60% → −14.25%，改善 1.35 點。約第 89 名是事後估計。

### 11. 1.35 點從哪來、24 日對照與名次（約 19 秒）

> Avoiding Unimicron saved over two points. Other trades gave much of that back. The gate changed which stocks we held, but simply scaling down F4 saved almost as much, 1.22 points. Only five of fifty past seasons matched or beat the replay gain.

等比例降低曝險可改善約 1.22 點。閘門靠調整持股組合，平均現金甚至略低於 F4。開發期只有 5／50 季改善至少 1.35 點。

### 12. 反思：下一次怎麼做（約 19 秒）

> We dropped skewness because it only told us what to avoid. Next time, we'd test those warnings separately. And our AI never proposed a change, so when it stopped working, we didn't notice. We'd track failed reviews separately from decisions to do nothing.

偏態因子沒有單獨做過避險測試。AI 正常時沒提案，故障時也沒改單，需要獨立的失敗警示。

### 13. 結尾（約 1 秒）

> Thank you.
