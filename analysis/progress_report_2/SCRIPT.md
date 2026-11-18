# 錄影講稿（Progress 2）

> 由 `deck/make_script.py` 從 `deck/notes.json` 與 `SLIDES.md` 產生，不要手改；改講稿請改 `deck/build_deck.js`。
> **必唸 520 字**（每分鐘 145 字約 3 分 35 秒，加換頁約 3 分 55 秒）；**可選 57 字**（標 ⏭ 的頁，時間不夠就不唸，畫面停 2～3 秒）。錄完實測不超過 4 分鐘。
> 故事線：第 6 頁拋出兩個問題 → 第 7～11 頁回答「為什麼落後前段」→ 第 12～19 頁回答「AI 有沒有幫上忙」→ 第 20 頁回頭收束。
> 每頁「關鍵數字」口頭一定要講到；標「推測」的內容口頭也要說是推測。

## 開場

### 1. 封面

> Hi, we are Team 07. Here is what fifteen trading days taught us.

中文：大家好，我們是 Team 07。以下是這 15 個交易日教會我們的事。

<sub>13 字</sub>

### 2. 大綱　⏭ 可選

> Our route: a recap, our result, what the live run taught us, the AI's four levels, and what comes next.

中文：路線是：回顧、我們的成績、線上運作學到的事、AI 的四個層級，最後是下一步。

<sub>20 字</sub>

## 背景：我們做了什麼

### 3. Progress 1 回顧

> In progress one we cleaned three kinds of data with no look-ahead, and a five-gate funnel cut two hundred seventy-one factors to four. We went live on October twenty-seventh.

中文：在 Progress 1，我們清理了三種資料、不使用未來資訊，五道關卡把 271 個因子篩到 4 個。我們在 10 月 27 日上線。

**關鍵數字**：271 → 4 個因子；10/27 上線

<sub>29 字</sub>

### 4. 為什麼只有一種方法

> Then an unusual choice: we never switched methods. Trades must come from the AI agent with no human intervention, and our strategy was filed in advance, so we froze one method and tested the rest offline.

中文：接著是一個不尋常的選擇：我們從不換方法。交易必須由 AI Agent 產生、不能有人為介入，策略也事先申報了，所以我們凍結一種方法，其他的離線測試。

<sub>36 字</sub>

### 5. 17 次送件與排行榜

> We submitted seventeen times, once per trading day, with the same code; forty-one of forty-four orders came in the first two days. On November seventeenth we ranked two hundred first of three hundred eighty-eight.

中文：我們送件 17 次，每個交易日一次，程式相同；44 筆委託中有 41 筆在前兩天。11 月 17 日我們在 388 隊中排第 201 名。

**關鍵數字**：17 次送件；41/44 筆委託在前兩天；11/17 第 201 / 388 名

<sub>34 字</sub>

## 轉折：拋出兩個問題

### 6. 結果：虧損幾乎都是大盤

> The twist: benchmark E0, our own rules weighted by market cap, lost twelve percent; we lost only half a point more. All three hundred eighty-eight teams lost money. So two questions: why do we trail the leaders, and did the AI help?

中文：轉折在這裡：基準 E0 是我們自己的規則照市值配置，虧了 12%；我們只多輸半個百分點。全部 388 隊都賠錢。所以有兩個問題：為什麼落後前段？AI 有沒有幫上忙？

**關鍵數字**：E0 −12%；我們多輸 0.5 點；388 隊全部賠錢

<sub>42 字</sub>

## 問題一：為什麼落後前段？

### 7. 心得：名次跟著大盤走

> First, our rank simply followed the market: up after rallies, down on crash days, flat after election week.

中文：先看名次：它就是跟著大盤走，大漲後上升、大跌日下滑，選舉週之後幾乎不動。

<sub>18 字</sub>

### 8. 心得：差距在 5 個大跌日拉開

> The gap opens on five crash days: the top fifty fell about forty percent as much as the market; we fell ninety. Skill or luck? Fifteen days cannot tell.

中文：差距在 5 個大跌日拉開：前 50 名只跌了大盤的約四成，我們跌了九成。是能力還是運氣？15 天分不出來。

**關鍵數字**：5 個大跌日；前 50 名跌大盤的約 40%，我們 90%

<sub>29 字</sub>

### 9. 心得：前段沒有固定的領先者　⏭ 可選

> And the leaders are not a fixed club: about thirty percent of the top fifty change every day.

中文：而且領先者不是固定的一群：前 50 名每天約三成換人。

**關鍵數字**：前 50 名每天約 30% 換人

<sub>18 字</sub>

### 10. 心得：幾檔電子股拖累，不是台積電

> Inside our portfolio, a few tech stocks cost us about two points against E0. TSMC, surprisingly, explains nothing.

中文：在我們的組合裡，相對 E0，幾檔電子股讓我們損失約 2 點。意外的是，台積電與此無關。

**關鍵數字**：幾檔電子股 ≈ −2 點；台積電無關

<sub>18 字</sub>

### 11. 心得：分數前 22 名，我們只持有 10 檔（探索性）

> Then a surprise: we held only ten of our score's twenty-two top stocks. Those twenty-two, equally weighted, lost ten point three percent; we lost twelve and a half. Next we test picking and weighting separately.

中文：接著一個意外：我們自己的分數前 22 名，我們只持有 10 檔。等權買這 22 檔賠 10.3%，我們賠 12.5%。下一步把選股和配權重分開檢驗。

**關鍵數字**：前 22 名只持有 10 檔；等權 −10.3% vs 我們 −12.5%

<sub>35 字</sub>

## 問題二：AI 有沒有幫上忙？

### 12. AI 的四個權限層級

> Now the second question: the AI, at four levels of authority. Level one ran live as a brake; levels two to four we tested offline.

中文：接下來是第二個問題：AI，分四個權限層級。第 1 級在線上當煞車；第 2 到 4 級我們離線測試。

<sub>25 字</sub>

### 13. 第 1 級（線上）：一筆委託都沒改

> Live, the AI wrote forty cards but changed not one order: our narrow rules blocked every negative card. Did holding back cost us? Not visibly.

中文：在線上，AI 寫了 40 張卡，卻一筆委託都沒改：過窄的規則擋下了每張利空卡。沒出手有吃虧嗎？看不出來。

**關鍵數字**：40 張卡；改了 0 筆委託

<sub>25 字</sub>

### 14. 第 1 級（線上）：沒出手，看不出吃虧　⏭ 可選

> Stocks with a card did no worse afterwards, and two later crashes were unrelated to what the AI read.

中文：有卡的股票之後沒有比較差，兩個事後大跌也和 AI 讀到的內容無關。

<sub>19 字</sub>

### 15. 第 2 級（離線）設計：拿掉規則，問它會漲還是跌

> What if we removed the rules? At level two, offline, the AI judged each stock up or down, and we tested its calls against shuffled answers.

中文：如果拿掉規則呢？第 2 級，離線：AI 判斷每檔股票會漲還是跌，我們拿它的判斷和打亂後的答案比較。

<sub>26 字</sub>

### 16. 第 2 級結果：還沒有證據顯示 AI 會判斷個股

> The answer: no evidence yet. Up calls beat down calls by just zero point one five percent a day, within chance. One surprise: it mostly bet on reversals, while these weeks rewarded momentum.

中文：答案：還沒有證據。說漲比說跌每天只多 0.15%，在隨機範圍內。一個意外：它多半押反轉，而這幾週是動能延續。（33 字）

**關鍵數字**：說漲 − 說跌 = +0.15%/天，在隨機範圍內（90% 區間 −0.40～+0.68）

<sub>33 字</sub>

### 17. 第 3 級（離線）設計：天花板只有約 5 點

> Level three: can the AI read market news and raise cash before a crash? Even perfect timing saves only about five points.

中文：第 3 級：AI 能不能讀市場新聞、在大跌前提高現金？就算擇時完美，也只少跌約 5 點。

**關鍵數字**：完美擇時天花板 ≈ 5 點

<sub>22 字</sub>

### 18. 第 3 級（離線）結果：讀了新聞，還是猜不出大盤

> No sign of timing. Of nine up-or-down calls, two were right; always saying down on those days got five. Its cash advice beat holding the same average cash by only zero point four points, almost all on one day.

中文：看不出擇時能力。9 次說漲或說跌，只對 2 次；同樣這幾天永遠說跌對 5 次。它的現金建議只比持有同樣的平均現金好 0.4 點，而且幾乎全在一天。

**關鍵數字**：AI 2/9 vs 永遠猜跌 5/9（同 9 天）；現金 +0.4 點，其中 11/16 一天 +0.64

<sub>39 字</sub>

### 19. 第 4 級（離線）：全權選股沒贏規則

> Level four goes all the way: a teammate let the AI pick every stock. It lost the backtest, mostly to turnover; nine contest days are too few to count.

中文：第 4 級走到底：一位組員讓 AI 選全部股票。它輸了回測，主要輸在換手；比賽期 9 天太少，不能算數。

**關鍵數字**：回測 +3.6% vs 規則 +6.0%（輸在換手）；比賽期只有 9 天

<sub>29 字</sub>

## 收束：回答兩個問題

### 20. 反思

> Back to our two questions. The loss is the market's; the gap to the leaders is crash-day exposure. And the AI has not helped yet: no order changed, no timing edge, no stock-picking edge. That narrows where to look.

中文：回到我們的兩個問題。虧損是大盤造成的；跟前段的差距在大跌日的曝險。而 AI 還沒幫上忙：沒改任何委託、沒有擇時優勢、沒有選股優勢。這縮小了我們該找的方向。

<sub>39 字</sub>

### 21. 困難與下一步

> Our challenges, AI quota and timeouts, are fixed. Next we backtest exposure and portfolio construction, and keep testing the AI offline before giving it more authority. Thank you.

中文：我們遇到的困難是 AI 額度和逾時，已經修好。接下來回測曝險與組合建構，並在給 AI 更多權限之前繼續離線測試。謝謝。

<sub>28 字</sub>

## 結尾

### 22. 謝謝

（不唸，畫面停 2～3 秒）
