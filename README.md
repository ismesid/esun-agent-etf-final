# Can We at Least Lose Less? Stock Selection and Downside Risk in a 24-Day ETF Contest

**Team 07, Data Mining 2026** · 凃智中 · 張津銪 · 林芷瀅 · 許家炘<br>
AI CUP 2026 E.SUN “Building Optimal ETF Portfolios Using AI Agents” · contest team `TEAM_11586`

**Result:** −15.52% over the contest, 117th of 346 teams (95th among students). We did not reach the semifinal.

**Interactive website:** <https://ismesid.github.io/esun-agent-etf-final/> (Traditional Chinese; [English version](https://ismesid.github.io/esun-agent-etf-final/?lang=en)). It tells the same story with interactive charts and links to the full reports.

## Final deliverables

| File | What it is |
|---|---|
| [Team07_Final_Report.pdf](analysis/final_report/Team07_Final_Report.pdf) | Final report (6 pages). The full text is also reproduced [below](#final-report). |
| [Team07_Final.pptx](analysis/final_report/Team07_Final.pptx) | Final presentation slides (13 slides) |
| [SCRIPT.md](analysis/final_report/deck/SCRIPT.md) | Narration script for the video |

## Where things are

| Folder | Contents |
|---|---|
| [analysis/final_report/](analysis/final_report/) | Post-contest experiments (E1–E5, safety-gate replay), report source, figures and slides. Code and freeze record: `e1_…`–`e5_…py`, `live_cf/`, `FREEZE.txt` |
| [analysis/progress_report_2/](analysis/progress_report_2/) | Second progress report: performance attribution, AI audit, AI prediction tests, leaderboard analysis, slides |
| [analysis/progress_report_1/](analysis/progress_report_1/) | First progress report: factor screening and model selection, slides |
| [competition/](competition/) | The live trading system used in the contest (F4 scoring, order rules, AI event layer, submission scripts) |
| [research/](research/) | Pre-contest research: factor screening, machine learning, graph and text mining |
| [prototypes/](prototypes/) | Early prototypes, including the multi-agent version |
| [results/](results/) | Official daily contest records and the documents we submitted |
| [docs/](docs/) | Contest rules, system documentation, handoffs and meeting notes |
| `data/` | Raw and derived data. Kept locally, not in git (see `data/README.md`) |

Most working documents inside these folders are in Chinese. The report below is the English version we submitted.

The full development history is in the earlier repository [TyrannosaurusR/DataMiningFinalProject2026](https://github.com/TyrannosaurusR/DataMiningFinalProject2026). This repository reorganizes its contents without the git history.

---

# Final Report

**Abstract.** We screened 271 factors to build an automated fund for the AI CUP E.SUN ETF contest. Our four-factor strategy (F4) beat a market-cap-weighted benchmark by 0.71 percentage points per 24-day season in backtests. That lead fell to 0.25 points when we repeated factor selection each year using only past data. In the contest, our fund lost 15.52% and placed 117th out of 346 teams. Our AI reviewed company news but changed no orders in 17 audited submissions. Our benchmark lost 15.62% during the contest. We had put more weight on average returns than on the risk of a single bad season. After the contest, we tested a safety gate that limited purchases of risky stocks. It reduced losses on benchmark down days in all seven 2026 seasons but improved total return in only three. In a replay, the rule improved our return from −15.60% to −14.25%. Simply scaling back our exposure reproduced 1.22 of that 1.35-point gain.

## 1 Introduction

Each team had NT$1 billion in virtual cash and 150 Taiwanese stocks to choose from. An agent had to trade without human intervention. The top six student teams by cumulative return would advance. We chose our strategy by its average return after costs. Then our benchmark fell 15.62% over the contest’s 24 trading days. Even the winning team lost 8.39%. Could we have limited our losses without giving up too much when the market recovered?

## 2 Related Work

We drew price and volume signals from *101 Formulaic Alphas* (Kakushadze, 2016) and Qlib’s Alpha158 (Yang et al., 2020). Testing hundreds of signals increases the chance of finding a pattern by luck (Harvey et al., 2016). Frequent trading can also wipe out an apparent advantage (Novy-Marx & Velikov, 2016). We therefore adjusted for multiple tests and compared portfolios after costs.

Gu et al. (2020) found that tree models can improve return forecasts. We tested whether better stock rankings translated into higher returns in Taiwan. We also looked for information in customer relationships (Cohen & Frazzini, 2008) and financial news (Tetlock, 2007).

Stocks that fall more in declining markets can earn higher average returns (Ang et al., 2006). Moreira and Muir (2017) found benefits to reducing exposure when volatility rises. For a short contest, we wanted to know how much upside we would give up by limiting downside risk.

## 3 Data and Preprocessing

**Stock universe.** We used Taiwan Economic Journal (TEJ) data on prices, financials, foreign ownership and monthly revenue from January 2018 through October 14, 2026. Official daily files took over on October 15. Of the 150 largest stocks in 2018, 59 were missing from the 2026 list. Using the latest list would favor firms that had grown since 2018. We rebuilt the universe each July using market values at the time and required 120 trading days of listing history. The resulting 2026 list covered 148 of the 150 contest stocks.

**When information became available.** We used monthly revenue only after release. Company links from annual reports became available on the upload date. We used patent records from the day after grant and director holdings from the 15th of the following month. We also used industry input–output tables. We collected financial news for 104 stocks and matched it with official announcements. Checking 29 articles revealed a median eight-hour gap between the source timestamps and local publication times. We converted the timestamps from UTC to Taiwan time. Only articles published before 08:30 qualified for same-day use. We merged reports about the same stock and event type on the same trading day. This kept one revenue announcement from counting as several independent events.

**Scores and missing data.** Each day we ranked eligible stocks on each factor and standardized the ranks so we could combine variables measured in different units. We discarded revenue data more than 75 days old. For a stock with missing factors, we rescaled the available weights if they covered at least half the original total. Otherwise we left the stock unscored.

**Study periods.** For the final experiments we used August 2018 through 2024 for development and 2025 for validation. We had already seen the validation data. We froze the code before running the final evaluation once on January 1 through October 13, 2026. Earlier work had used data from all three periods.

## 4 Methods

### 4.1 Building a portfolio

We simulated the contest in 24-trading-day periods, which we call seasons. The benchmark (E0) held the 22 largest eligible stocks by market value, subject to contest limits. Our strategy also held 22 stocks. It started with market-cap weights and gave more weight to stocks with high factor scores. Both portfolios used the same trading rules, cash limits and costs. E0 let us estimate what we would have earned from holding large stocks without using any of our signals. If both portfolios fell by roughly the same amount, our loss alone would tell us little about the quality of our stock rankings.

### 4.2 Selecting four factors

We added local revenue, ownership and valuation measures to the price and volume signals. We recorded which of the 271 candidates had an economic rationale. Only those candidates could enter F4. We measured each factor’s predictive power with its information coefficient (IC), the daily rank correlation between its scores and stock returns over the next five trading days.

![Five steps from 271 candidate factors to F4](analysis/final_report/figures/paper/f12_funnel.png)

*Figure 1. How we selected F4. The last step tests whether the signal survives across years and can guide purchases.*

We removed weak signals. We also dropped factors whose rankings changed too quickly to trade, using a five-day rank autocorrelation cutoff of 0.2. We tested mean IC with Newey–West standard errors (Newey & West, 1987). We applied Holm’s (1979) correction at 5% to prior hypotheses and controlled the false discovery rate at 10% for mined signals (Benjamini & Hochberg, 1995). Within each group of highly correlated factors, we kept one representative and checked whether it added information beyond factors already selected.

We repeated selection seven times, leaving out one year at a time from 2018–2024. A factor had to survive at least five runs with the same sign. After seeing early results from 2025–2026, we added two rules. We kept one factor per family and required its top 20 stocks to beat the market after costs. The second rule eliminated 60-day return skewness. It identified stocks to avoid, but buying its highest-ranked stocks lost money after costs.

*Table 1. Factors and rounded weights used in the contest.*

| Factor | Measure | Weight |
|---|---|---|
| Dividend yield | Cash dividend per share ÷ price | 30% |
| Foreign ownership | Fraction of shares held by foreign investors | 25% |
| 60-day trend | Share of up days minus share of down days | 24% |
| Revenue surprise | Year-over-year revenue growth standardized against the prior 12 months | 21% |

We weighted the four standardized ranks by the absolute value of each factor’s mean IC. We estimated the live weights using data through 2024. In backtests we re-estimated weights in each training window. We chose a 60-day trend after comparing three windows. In 2018–2022 the IC rose from −0.017 at five days to −0.001 at 20 days and 0.018 at 60 days.

### 4.3 Testing other ways to rank stocks

We trained LightGBM (Ke et al., 2017) on 235 factors and compared it with F4 and an equal blend of their scores. Training began in August 2018. We expanded the window each year, leaving a 21-trading-day gap before the test year to prevent label overlap. To reduce turnover we also tested a slower model with a 20-day target and smoothed scores. We tried giving recent data more weight. Finally, we kept F4’s stock choices and let LightGBM decide when to trade. Random delays served as a control.

We compared net returns over 48 non-overlapping seasons in 2020–2024. We had already used those years to choose F4’s four factors. To see how much this mattered, we repeated factor selection using only data available before each test year.

### 4.4 Company links and news

We linked firms through customer relationships, shared directors, similar patents, business descriptions and industry input–output data. For each supplier, we used its customers’ recent excess returns to predict its next five-day return. We controlled for momentum in the supplier’s own stock and industry and tested the relationship by permutation. The graph used the July 2026 stock list, so it retained the selection bias discussed in Section 3.

Our first news parser attributed TSMC’s 54% revenue growth to a supplier named later in the headline. We changed the parser to extract numbers only after the target firm’s first mention. Articles that never named the firm supplied no number. We then compared five-day abnormal returns after news and exchange notices with returns after randomly chosen dates.

### 4.5 Live trading and the AI audit

Each night the rules converted F4 scores into orders. Claude reviewed announcements and news for 40 candidates, including current holdings and proposed purchases. It could pause purchases of up to three stocks per day based on news or announcements. Selling required an official filing confirming one of six serious events, such as a restatement or trading halt. The rules set all share counts. A separate AI step wrote the daily explanation. If the event review failed, the system submitted the original F4 orders.

We compared orders before review, after review and at submission. Separately, we tested whether Claude could predict how stocks would react to events. Of 1,053 eligible stock-day observations, the model processed 862 before its quota ran out. We could score 683 after excluding invalid responses and incomplete return windows. We compared daily abnormal returns for its positive and negative predictions.

### 4.6 Measuring and managing downside risk

**Which stocks held up (E1)?** For each stock we computed its return over the next 24 trading days and its average daily return on days when E0 fell within that window. We ranked stocks on each outcome. The rank correlations of a factor with these two outcomes give its return IC and safety IC. We repeated the analysis after removing the part of each factor associated with firm size and market beta (β).

**Could we see the risk coming (E2)?** We predicted the sum of E0’s losses on down days over the next 24 trading days. Our baseline used E0’s trailing 20-day volatility. We added a stress score that averaged the historical percentile ranks of two measures, the fraction of stocks below their 20-day moving average and the fraction with net foreign selling. We then added the change in margin debt from Taiwan Stock Exchange data. We compared each model with the preceding one using the change in predictive R².

**Did changing the portfolio help (E3)?** We measured downside capture (C<sup>−</sup>) by summing our daily returns on days when E0 fell and dividing by E0’s summed returns on those days. If E0 lost 10% in total and we lost 8%, C<sup>−</sup> was 0.80. Lower values indicate smaller losses relative to E0. We computed upside capture (C<sup>+</sup>) the same way on days when E0 rose.

We tested two changes to F4. The **safety gate (P1)** ranked stocks daily on 60-day volatility and downside β. We estimated downside β as the slope of stock returns against E0 returns on days when E0 fell within the last 120 trading days. We averaged the two percentile ranks, giving lower volatility and lower downside β equal weight. The gate blocked new purchases and increases in the bottom 20%. It allowed us to keep existing positions. The second change (P2) dropped foreign ownership from F4. We also tested a 15% cash target (C1) and a screen excluding high-β stocks (C2).

The earlier backtests left a decision day between seasons. E3 ran them back to back, giving 50 seasons in 2020–2024, 10 in 2025 and 7 in 2026. For each period, we pooled daily returns across seasons. Our main test measured the reduction in C<sup>−</sup> relative to F4 in 2026. We set 0.10 as the smallest useful reduction in advance. We resampled paired returns in 10-day blocks 10,000 times and applied Holm’s correction to the two one-sided tests of improvement at a familywise level of 0.10.

**Additional checks.** We compared daily scoring with holding the opening portfolio (E4). We also compared the first 15 contest days with the opening 15 days of each development season (A).

To measure diversification (E5), we compared the average squared return of individual holdings with the squared return of their equal-weighted portfolio. We summed each quantity over the same days and divided the first sum by the second. The ratio estimates how many independent stocks would give the same diversification. We defined large moves as the top 20% of absolute daily E0 returns in development and quiet days as the bottom 40%. We checked these patterns in 2025 using the same cutoffs.

## 5 Results

### 5.1 Final standing

From October 27 to November 27, 2026, our fund lost **15.52%**. We placed **117th out of 346 teams** and 95th among students. We missed the semifinal. The sixth student team lost 9.70%. The TAIEX fell 14.62%, but E0 gives us a closer comparison because it traded under the same constraints. We finished just ahead of E0, which lost 15.62%.

![The highlighted row for TEAM_11586 shows rank 117 and a return of −15.52%](analysis/final_report/paper/leaderboard_crop.png)

*Figure 2. Final public leaderboard on November 27. The highlighted row shows our team, TEAM_11586.*

### 5.2 Why we chose F4

F4 beat E0 by an average of 0.71 percentage points per season across the 48 backtests (95% confidence interval, 0.43 to 1.15). All return differences below are in percentage points.

LightGBM ranked stocks slightly better than F4 but traded 4.4 times as much. Even before costs, it earned 1.96% per season against F4’s 2.24%. Slowing it down raised its net return by 0.86 points to 1.24%, close to E0. The ensemble ranked stocks best (IC 0.064), yet F4 still earned more after costs (Figure 3). Giving recent data more weight did not help. LightGBM’s timing decisions performed no better than random delays.

![F4 earned the highest net return while the ensemble had the highest rank IC](analysis/final_report/figures/paper/f13_models.png)

*Figure 3. Stock ranking accuracy and average net return over 48 seasons. Larger dots indicate more turnover. The dashed line marks E0. The slower model used a different prediction horizon.*

When we repeated factor selection each year, no factor qualified in 2020 and only foreign ownership qualified in 2021. The average lead over E0 fell to 0.25 points and missed the 5% significance threshold (Holm-adjusted *p* = .085). Dropping any one of the four factors reduced the average return by only 0.07 to 0.15 points per season.

### 5.3 What company links and news added

Customers’ returns over the previous five days weakly predicted suppliers’ returns (slope 0.0163, *t* = 3.52). We tried this window after seeing the one-day result. Extending the annual reports back to 2012 reduced the slope to 0.0117, below our significance threshold across 60 tests. Adding graph features did not improve F4’s returns.

Monthly revenue news showed no clear effect. After 489 exchange notices flagging unusual trading or imposing restrictions, stocks lagged by 0.83% on average over five days (*p* = .002, below the Bonferroni cutoff of .0042). Prices may already have been reversing after unusual trading. We kept the notices as risk flags.

### 5.4 What happened during the contest?

**Following the market.** By November 16, we had lost 12.51%, just 0.54 points more than E0. Our estimated β fell from 1.14 in backtests to 0.86 in the contest (90% interval, 0.83 to 0.90). On each of the five largest down days, we lost less than E0, yet the leading teams generally lost even less. We also captured little of the rebounds. Over those first 15 days, our downside capture of 0.918 was typical for F4, while our upside capture of 0.810 ranked at the sixth percentile of the development seasons (A). E0 lost 11.97% in those 15 days. Its worst comparable start in development was a loss of 8.3%.

**Why the AI made no changes.** On the 12 days the event layer worked, 407 of 480 candidate stock-days had new evidence. Of these, 107 included official filings. Most concerned routine business, such as equipment purchases. None documented a qualifying reason to sell. The AI wrote 40 assessments. It flagged five as mildly negative but proposed no changes. On the first day, the AI received 12 documents on Unimicron and 11 on Nan Ya Plastics. It could have paused either purchase but proposed neither. These were the two stocks the safety gate would later block.

Orders matched F4 in all 17 submissions audited through November 17. From November 12, timeouts and then an exhausted API quota forced the system to fall back to F4. We missed the failure for days.

Would more freedom have helped? In the separate prediction test, stocks the AI expected to rise beat those it expected to fall by just 0.15 points per day (90% interval, −0.40 to +0.68, *p* = .31). The gap disappeared after industry adjustment. When we asked the AI to use market news to adjust cash, it predicted the direction correctly on only two of the nine days it took a view.

### 5.5 What reduced losses on down days?

**Risk signals (E1).** Dividend yield had a safety IC of 0.122, which remained positive at 0.067 after controlling for size and β. Foreign ownership looked risky at first. Its safety IC moved from −0.099 to −0.004 after the same controls, while its return IC remained positive at 0.045. Removing it could sacrifice useful information. Market β showed the strongest warning (−0.343). The two measures used by the gate, volatility and downside β, had safety ICs of −0.273 and −0.247.

![After adjusting for size and beta, the safety IC of foreign ownership moves close to zero.](analysis/final_report/figures/paper/f03_e1.png)

*Figure 4. Arrows show the change after adjusting for size and market β. Foreign ownership (orange) retains its return signal but loses most of its association with downside risk.*

**Early warnings (E2).** Adding market stress to volatility improved forecasts only in 2025. Adding margin debt to that model raised predictive R² by 20.5 percentage points in 2026, but the estimate came from 163 overlapping forecast windows. We saw no comparable gain in either earlier period. We found no reliable trigger for switching the gate on and off.

**Portfolio changes (E3).** Both rules reduced downside capture in all three periods (Table 2). In 2026, P1 lowered it in **all seven seasons** but earned a higher return in **only three**. The estimated reduction of 0.119 exceeded our target of 0.10, though the interval included smaller effects.

*Table 2. Reductions in downside capture and changes in mean return per season relative to F4.*

| Period | Rule | ΔC<sup>−</sup> | 90% CI | ΔReturn (pts) |
|---|---|---|---|---|
| Development | P1 | 0.077 | [0.054, 0.099] | +0.08 |
|  | P2 | 0.111 | [0.092, 0.131] | −0.13 |
| 2025 | P1 | 0.038 | [0.018, 0.058] | −0.09 |
|  | P2 | 0.142 | [0.095, 0.178] | −0.52 |
| 2026 | P1 | 0.119 | [0.069, 0.166] | −0.19 |
|  | P2 | 0.162 | [0.126, 0.192] | −2.49 |

*Positive ΔC<sup>−</sup> means less downside capture. Intervals are individual bootstrap intervals. Both 2026 tests of a reduction had Holm-adjusted *p* < .001.*

Dropping foreign ownership (P2) cut downside capture more than the gate did, but it also missed more of the rallies. In 2026, P2 cost 2.49 points per season against just 0.19 for P1. In development and 2026, P1 captured more upside than a mix of F4 and cash with the same downside capture. That advantage disappeared in 2025 (Figure 5).

![Upside versus downside capture for F4, the two rules and controls, by period](analysis/final_report/figures/paper/f06_e3.png)

*Figure 5. Each dotted line shows F4 mixed with cash. A point above it captures more upside at the same downside capture. The orange point marks the gate (P1). Moving left means losing less on E0’s down days.*

**Why we chose the gate.** In 2026, targeting 15% cash (C1) resulted in just 7.7% cash on average and reduced downside capture by 0.049. The low-β screen (C2) reduced it by 0.322, but cost 2.79 points per season. P1 gave up less return than either control, so we used it in the replay.

**Holding the opening portfolio (E4).** Skipping daily updates changed average returns by +0.01, +0.14 and −0.54 points per season in development, validation and evaluation. Neither approach consistently earned more.

**Diversification (E5).** In development, our 22 holdings provided as much diversification as 12.3 independent stocks on quiet days. That number fell to 1.7 on big down days and 2.0 on big up days. Selecting days with large market moves partly accounts for this pattern. We found no clear difference between large declines and large rallies.

### 5.6 Replaying the contest with the safety gate

We first checked whether our simulator could reproduce the original orders. It matched all 15 archived daily order sets exactly. For the last nine days, we used official data retrieved after the contest and kept monthly revenue at the values known on November 16. The replayed F4 finished at −15.60%, close to the actual −15.52%. The platform corrected one fill price after submission. Over the first 15 days, the largest daily gap between simulated and actual fund value was 0.016 percentage points of starting capital. We compared the two simulated strategies under the same trading assumptions. We fixed the replay rules before running the gate once.

With P1 active from day one, the replay ended at **−14.25%**, a gain of **1.35 points**. Blocking purchases of Unimicron, which fell 40%, saved 2.02 points. Avoiding Nan Ya Plastics saved another 0.77. Other trades and costs gave back 1.40 points, with a further −0.04 from compounding. Chroma fell outside the riskiest 20% on day one. The revised portfolio held more of it, and the stock lost 45%.

![The gate improved the 24-day replay by 1.35 points. Avoiding Unimicron alone contributed 2.02 points.](analysis/final_report/figures/paper/f16_live_combo.png)

*Figure 6. Cumulative replay returns (top) and contributions to the gain over F4 (bottom). November 16 marks the last day with archived orders. Blue bars show avoided losses on Unimicron (3037) and Nan Ya Plastics (1303).*

**How much could we save with cash alone?** We scaled each daily F4 return by 0.922, the ratio of P1’s downside capture to F4’s in development. Keeping the balance in cash gave a return of −14.38%. That simple comparison reproduced **1.22 of the 1.35 points** without changing which stocks we picked. P1 itself held slightly less cash than F4 on average (2.94% versus 3.06%). It reduced market exposure by changing the mix of stocks.

On the final leaderboard, −14.25% would place us around **89th** overall and 73rd among students, still 4.55 points short of the semifinal. Only 5 of 50 development seasons showed a gain of at least 1.35 points. The median gain was 0.13 points.

## 6 Discussion and Reflection

### 6.1 Labels, evaluation and monitoring

**Labels.** We trained our stock ranking models to predict future returns. We also required each factor to make money by buying its top-ranked stocks. This is why we discarded skewness. Our screening rules left no room for a signal that only warned us what to avoid. Measuring performance on down days gave us a way to evaluate those warnings. We still have to test whether skewness itself would help.

**Evaluation.** We caught one mismatch early. The ensemble ranked stocks best, but F4 earned more after costs. We missed another when we chose a strategy by its average return across many seasons. The contest gave us one season. The average told us little about how closely our portfolio would follow a sharp decline or how much of a rebound it would capture.

Our mid-contest review also showed where the ranking lost influence. Dividend yield and trend still had positive rank correlations with returns (0.32 and 0.28). Yet many of the highest-ranked stocks never entered the portfolio because we started with market-cap weights and tilted them toward the scores. A factor can rank stocks well and still have little effect on the orders we send.

**Monitoring.** We checked whether the submitted orders were valid. Those checks could not tell us whether the AI had reviewed the news and decided to do nothing or had failed to run. We also gave it authority over individual company events, leaving it little room to respond when many stocks fell together. The two stocks blocked in the replay illustrate the gap. The AI saw news about both, but the gate needed no news at all. It used how much their prices moved and how they behaved on earlier down days.

### 6.2 How much did bias inflate our results?

Using the 2026 stock list throughout the backtest gave an equal-weighted annual return of 26.0%. Rebuilding the list each year cut it to 12.8%. In a separate simulation, using publication dates alone made the news effect look about 50% larger because afternoon stories counted as morning information.

Choosing F4 with the full history gave us a 0.71-point lead per season. Selecting factors year by year left 0.25 points. The early years also had less training data, so we cannot attribute the entire gap to hindsight. We would use the smaller estimate when setting expectations. Rebuilding the stock list and dating the news fix specific errors in the data. Repeating the selection process answers a harder question. Would we have picked the same factors at the time? In the first test year, we would have picked none.

### 6.3 What helped once we measured downside risk?

We found it easier to identify vulnerable stocks than to predict when losses would be large. The gate therefore ran every day. Holding 22 stocks offered little protection when they moved together. In development, stocks the gate flagged fell 1.42 times as much as E0 on big down days, compared with 0.84 for the others. On big up days, the same groups gained 1.13 and 0.67 times as much as E0, respectively. Avoiding them helped during the contest decline but also limited our gains during rebounds.

In the replay, the gate reduced downside capture by 0.074 and upside capture by 0.065. We benefited because losses dominated the season. In a rising market, the same trade-off could hurt our rank.

Simply scaling down F4 came close to the gate’s return. That calculation assumed a fixed fraction of F4’s daily exposure. It left out any trades needed to maintain that fraction. We still need a comparison under identical trading constraints.

### 6.4 Limitations

We could not rule out prior knowledge in the AI prediction test. We planned a second test with company names hidden, but the model still identified 33 of 50 firms in a preliminary check. We dropped the masked comparison.

We had seen 2025 and 2026 data before adding the last two selection rules. We also used the 2026 stock list for the company graph. Freezing the final evaluation prevented further tuning but could not undo those decisions. The main test covered only seven seasons. Resampling whole seasons instead of 10-day blocks widened the 90% interval for P1’s reduction to [0.062, 0.184]. Both intervals include reductions below our target of 0.10.

We checked whether a single day drove the replay result. Omitting each down day in turn left the reduction in downside capture positive, ranging from 0.067 to 0.086. One stock had a much larger effect. We designed the gate after watching Unimicron fall, and avoiding it saved more than the entire net gain in the replay.

## 7 Conclusion

We could have lost less in this contest. F4 kept pace with our benchmark, but both lost over 15%. The gate improved the replay by 1.35 points, enough to move us from 117th to about 89th on the final leaderboard. We would still have missed the semifinal. Scaling down F4 brought the loss to 14.38%, close to the gate’s 14.25%. Across the three periods, the gate consistently lowered downside capture. It did not consistently improve the return that determined our rank.

Next time, we would test each factor twice, once for picking stocks to buy and once for identifying stocks to avoid. Before choosing a portfolio, we would compare its worst 24-day seasons and its gains during rebounds alongside average net return. We would run the same comparison against F4 with a fixed cash allocation. That would show whether changing the stock mix adds enough value to justify the extra trading.

Before launch, we would replay past announcements to measure how often the AI had grounds to act. During trading, we would track completed reviews, proposed changes and failed calls separately. A failed review should trigger an alert even if every order passes validation.

## References

Ang, A., Chen, J., & Xing, Y. (2006). Downside risk. *The Review of Financial Studies, 19*(4), 1191–1239. [https://doi.org/10.1093/rfs/hhj035](https://doi.org/10.1093/rfs/hhj035)

Benjamini, Y., & Hochberg, Y. (1995). Controlling the false discovery rate: A practical and powerful approach to multiple testing. *Journal of the Royal Statistical Society: Series B (Methodological), 57*(1), 289–300. [https://doi.org/10.1111/j.2517-6161.1995.tb02031.x](https://doi.org/10.1111/j.2517-6161.1995.tb02031.x)

Cohen, L., & Frazzini, A. (2008). Economic links and predictable returns. *The Journal of Finance, 63*(4), 1977–2011. [https://doi.org/10.1111/j.1540-6261.2008.01379.x](https://doi.org/10.1111/j.1540-6261.2008.01379.x)

Gu, S., Kelly, B., & Xiu, D. (2020). Empirical asset pricing via machine learning. *The Review of Financial Studies, 33*(5), 2223–2273. [https://doi.org/10.1093/rfs/hhaa009](https://doi.org/10.1093/rfs/hhaa009)

Harvey, C. R., Liu, Y., & Zhu, H. (2016). … and the cross-section of expected returns. *The Review of Financial Studies, 29*(1), 5–68. [https://doi.org/10.1093/rfs/hhv059](https://doi.org/10.1093/rfs/hhv059)

Holm, S. (1979). A simple sequentially rejective multiple test procedure. *Scandinavian Journal of Statistics, 6*(2), 65–70.

Kakushadze, Z. (2016). 101 formulaic alphas. *Wilmott, 2016*(84), 72–81. [https://doi.org/10.1002/wilm.10525](https://doi.org/10.1002/wilm.10525)

Ke, G., Meng, Q., Finley, T., Wang, T., Chen, W., Ma, W., Ye, Q., & Liu, T.-Y. (2017). LightGBM: A highly efficient gradient boosting decision tree. In I. Guyon, U. von Luxburg, S. Bengio, H. Wallach, R. Fergus, S. Vishwanathan, & R. Garnett (Eds.), *Advances in neural information processing systems* (Vol. 30, pp. 3146–3154). Curran Associates.

Moreira, A., & Muir, T. (2017). Volatility-managed portfolios. *The Journal of Finance, 72*(4), 1611–1644. [https://doi.org/10.1111/jofi.12513](https://doi.org/10.1111/jofi.12513)

Newey, W. K., & West, K. D. (1987). A simple, positive semi-definite, heteroskedasticity and autocorrelation consistent covariance matrix. *Econometrica, 55*(3), 703–708. [https://doi.org/10.2307/1913610](https://doi.org/10.2307/1913610)

Novy-Marx, R., & Velikov, M. (2016). A taxonomy of anomalies and their trading costs. *The Review of Financial Studies, 29*(1), 104–147. [https://doi.org/10.1093/rfs/hhv063](https://doi.org/10.1093/rfs/hhv063)

Tetlock, P. C. (2007). Giving content to investor sentiment: The role of media in the stock market. *The Journal of Finance, 62*(3), 1139–1168. [https://doi.org/10.1111/j.1540-6261.2007.01232.x](https://doi.org/10.1111/j.1540-6261.2007.01232.x)

Yang, X., Liu, W., Zhou, D., Bian, J., & Liu, T.-Y. (2020). *Qlib: An AI-oriented quantitative investment platform* [Preprint]. arXiv. [https://doi.org/10.48550/arXiv.2009.11189](https://doi.org/10.48550/arXiv.2009.11189)

## Team Contributions

| Member | Work | Share |
|---|---|---|
| 凃智中 | Project design, literature review, graph mining, portfolio and AI stock selection tests, integration, live submissions, joint AI event layer and first progress report | 26% |
| 張津銪 | Factor screening, prototype, daily trading pipeline, joint AI event layer, text generation and diversification study | 26% |
| 林芷瀅 | Multi-agent prototype, factor review, machine learning, performance attribution, AI audit and prediction tests, leaderboard analysis, experiments E1–E4, contest replay, final report and slides | 26% |
| 許家炘 | News collection, text mining, event studies, exchange risk flags and all presentation recordings | 22% |
