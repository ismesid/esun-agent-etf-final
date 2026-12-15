# Professor’s assessment — Team 07

## 1. Grade: A−, 91/100

I would award **27.3/30 for the report component**. With the corrections below and a convincing oral defense, I could see this becoming a 94–95.

A typical strong graduate project earns around 85–88 from me. It builds a reasonable dataset, compares several algorithms, evaluates them competently and acknowledges limitations. Your project goes considerably further. You investigated why apparently successful mining failed to produce the desired decision outcome, and subjected your proposed remedy to an unusually serious examination.

Finishing 117th would have almost no influence on my grade.

**The three strongest features**

1. **Genuine knowledge discovery.** The historical stock-universe reconstruction, the distinction between predictive accuracy and implementability, and the investigation of AI inactivity demonstrate that you learned from the data.
2. **Experimental maturity.** Temporal separation, comparison against executable benchmarks, placebo experiments, explicit decision rules and sensitivity analyses substantially exceed normal course expectations.
3. **Intellectual honesty.** Discovering that a simple exposure adjustment nearly reproduces your proposed improvement is probably the most impressive result in the report.

**The three things holding it back**

1. **The strongest claims occasionally outrun the evidence.** Several qualifications in the results disappear in the abstract and conclusion.
2. **Researcher selection bias remains incompletely disclosed.** The background documents contain a particularly important admission about how the final selection rules were developed.
3. **Breadth comes at the expense of understanding.** You sometimes report another experiment where I would prefer one sentence explaining exactly what a statistic measures or what competing explanation survives.

The four course requirements are covered. The main remaining opportunity is to demonstrate greater command of inference.

## 2. Methodological soundness

I inspected the rendered six-page PDF and HTML, both prior reviews, the research notes, implementation and saved results. I independently checked the season counts and exposure calculation using existing outputs. I did not rerun the locked evaluation.

### A. Feature selection has a more serious hindsight problem than disclosed

> “All thresholds were written into a configuration file before the funnel ran on 2018–24.” (§3.1)

This creates a misleading impression of prospective specification.

`因子篩選_方法說明.md`, §6.2, explicitly says the one-per-family and purchasability rules were introduced **after the previous version failed on 2025–26**. `MODEL_EXPERIMENT_PLAN_v1.md`, §1.2, confirms this.

Consequently, even the historical walk-forward funnel inherits design knowledge from subsequent years. The 21-day separation addresses overlapping labels, and the annual refitting is sound. Neither removes this researcher-level leakage.

I would replace the opening sentence with:

> The statistical screening thresholds were specified in advance. The family-diversity and purchasability rules were added after inspecting earlier failures in 2025–26, so even historical reselection retains design hindsight.

Two additional corrections:

- **“14 left”** conflicts with the 15 entries in `competition/outputs/p3/fold_manifest.csv`, `2025-26_viewed`, `gate4_selected`. The earlier presentation says 14. Reconcile the versions or omit this intermediate count.
- **“Mean absolute IC”** should be **“absolute mean IC.”** These are mathematically different. Historical F4 also re-estimated its weights within each training fold, whereas deployment froze the weights through 2024 (`p3_walkforward.py`, `src/live/factors.py`).

The Holm/BH distinction is appropriate. Specify Holm 5% for the prior family and BH 10% for exploratory candidates. Neither correction accounts for the subsequent redesign of the funnel.

### B. The model comparison is excellent, but its interpretation needs tightening

> “A LightGBM model that ranked stocks better lost after trading costs.” (Abstract)

It earned **+0.38%**, losing relative to E0 and F4. Say “underperformed both benchmarks after costs.”

> “Cutting turnover lifted it by 0.86 points a season.” (§4.2)

The arithmetic is correct. The causal attribution is too strong. The slower model simultaneously changed the prediction horizon, smoothing, recency weighting and training procedure (`MODEL_EXPERIMENT_RESULT_v2.md`, §§2–3).

The comparison supports turnover as an important explanation. It does not isolate its causal contribution.

All six rows of Table 3 otherwise agree with the model reports. The annual reselection result is particularly informative. Its +0.25 points has Holm-adjusted **p = 0.0852**, failing the original 5% criterion (`competition/outputs/p5/pairs.csv`). Mentioning that threshold would prevent confusion with E3’s 10% criterion.

I would also change “real but modest edge” to “modest historical advantage.” The reported 95% interval conditions on an already selected factor set.

### C. The AI explanation contains an actual implementation error

> “None came from a primary source, so even a perfect reader could not have acted.” (§5)

This is incorrect under your implemented permissions.

`competition/src/events/research.py`, lines 227–230, and `validate.py`, layers A and B, distinguish two actions. A qualifying news report with sufficient evidence could support **VETO_BUY**. Reducing an existing holding required primary evidence.

Both opening-day examples concern prospective purchases. Lack of primary evidence alone cannot establish that intervention was impossible.

Your stronger, defensible finding is that the deployed system proposed no interventions and changed no audited orders. Distinguish **12 functioning research days, 480 candidate stock-days, 17 audited submission runs and 24 contest days**. The outage limits what can be inferred about the remaining opportunities.

### D. The downside analysis contains a numerical error and a conceptual overclaim

> “Volatility is the strongest safety signal (IC −0.247).” (§4.4)

`data/derived/final_report/e1/ic_table.csv` gives:

| Feature | Raw safety IC |
|---|---:|
| BETA120 | −0.343 |
| VOL60 | −0.273 |
| VOL20 | −0.266 |
| STD60 | −0.247 |

The quoted number belongs to **STD60**, a price-dispersion measure. The implemented gate uses **VOL60**, the standard deviation of adjusted returns, as specified in the amendment to `PLAN_v2.md`. Correct this.

Likewise, “only because foreign-held stocks are large and high-β” overstates what residualization establishes. The association largely disappears after adjustment, which is consistent with confounding. Other explanations remain possible.

More fundamentally, safety IC measures average performance on benchmark-down days. Calling this “avoiding drawdowns” conflates two different risk measures.

### E. E3 inference is substantially sound

The paired moving-block bootstrap, null centering, Holm correction and predefined practical threshold agree with the implementation and saved tables. I verified every season-win count in Table 4.

I particularly appreciate the distinction between detecting a positive improvement and establishing an improvement of at least 0.10.

Two qualifications deserve space:

- The 90% intervals are **individual, unadjusted intervals**.
- The tiny adjusted p-values reflect the bootstrap simulation floor. They should be interpreted cautiously with seven seasons and potentially persistent market regimes.

The existing whole-season sensitivity interval for P1, **[0.062, 0.184]**, supports the same qualitative interpretation. That is more reassuring than another decimal place of significance.

E4 also deserves precision. `test_e4_table.csv` reports Hold−Daily of −0.54 points with a 90% interval of approximately [−1.03, −0.004]. “No reliable gain either way” obscures this marginal result. Say that holding showed no consistent advantage across periods.

### F. Graph and text mining need different levels of skepticism

> “Customers move suppliers … suppliers do not move customers.” (§4.2)

This is too causal and too definitive.

`圖探勘_圖譜有效性報告.md` discloses that the graph regressions used stocks selected by **July 2026 market capitalization**. This reintroduces precisely the selection problem celebrated in Table 1. The 150-stock subset was also favored after inspecting earlier results.

Furthermore, the extended-history coefficient of 0.0117 failed the broader 60-trial threshold. Describe a weak directional predictive association, with no detectable reverse effect. The graph portfolio conclusion is supported by `圖因子walkforward結果_v2.md`.

The text result is better handled. The −0.83%, 489 estimation events and five holdout events match `research/04_text_mining/README.md`. I would add that the conservative placebo p-value was **0.002**, passing the 12-test Bonferroni threshold. The existing reversal caveat is important because random event-free dates do not control for the abnormal trading that triggers notices.

### G. The counterfactual is persuasive until the abstract interprets it

> “About 1.22 of which simply comes from holding less stock.”

I reproduced the −14.38% scaled return. However, `live_cf/p1_2026-11-27/summary.json` reports mean cash of **3.06% for F4 and 2.94% for P1**. The gate actually held slightly more equity.

The scaled portfolio is a diagnostic comparator. It demonstrates that reduced exposure can reproduce most of the gain. It does not identify the gate’s causal mechanism.

Similarly, “Without Unimicron” is arithmetic attribution, not a simulated exclusion experiment. The final nine days also used monthly revenue frozen at November 16 (`PLAN_live_cf.md`, amendment two).

These distinctions materially improve the paper.

## 3. Did the TA revisions work?

**Yes. The report now looks unmistakably like a data-mining project.**

| Revision | Professor’s assessment |
|---|---|
| Table 1 | Excellent. The 26.0% → 12.8% finding makes preprocessing consequential. Clarify that the graph study retained a different universe. |
| Table 2 | Effective and economical. Keep the rejected skewness example, but acknowledge that avoidance signals can still help long-only portfolios. Your own gate illustrates this. |
| Table 3 | The intellectual centerpiece. Keep every row. |
| Figure 2 | Excellent. I checked it against the manifest. Explain that early folds had less training history, so instability partly reflects statistical power. |
| Worked examples | The erroneous 54% attribution is memorable. The graph example should drop “before its own price has moved,” which the construction cannot guarantee. |
| Box 1 | Worth keeping. It answers the reflection requirement directly. Correct the AI interpretation. |

Page 4 is overcrowded. Figures 4 and 5 mostly repeat surrounding prose, and their labels are tiny. I would remove Figure 4, retain its three principal estimates in one sentence, and shorten the AI market-timing paragraph. Use the recovered space for the methodological corrections. Keep the required leaderboard screenshot and course structure.

## 4. Questions I would ask in the oral examination

1. **If you had to defend exactly one discovery from this entire project, which would you choose?**  
   A strong answer would defend the observed ranking–implementation mismatch or the audited intervention failure, explain its evidence and explicitly bound its generality.

2. **How can a perfectly implemented walk-forward experiment still leak future information?**  
   Distinguish label leakage, universe construction, researcher adaptation and the later introduction of the family and purchasability rules.

3. **If skewness identifies stocks to avoid, why discard it while celebrating a safety gate?**  
   Recognize that a long-only investor can underweight or exclude stocks. Your original screening objective may have discarded useful defensive information.

4. **Why did the ensemble achieve the highest IC and still underperform?**  
   Discuss cross-sectional ranking versus portfolio weights, prediction horizon, turnover, concentration, transaction costs and the approximate gross-return comparison.

5. **Could a completely uninformative strategy pass your downside test?**  
   Yes. Holding cash mechanically lowers down-capture. Explain why upside capture, exposure-matched comparisons and total returns are necessary to interpret the result.

6. **How would you distinguish customer-information diffusion from common industry shocks?**  
   Explain dated edges, industry controls, matched graph permutations, selection bias, reverse-direction tests and the limitations of causal interpretation.

7. **Did the AI fail, or did your experiment fail to create opportunities for it to demonstrate value?**  
   Separate event prevalence, evidence eligibility, model judgment, validator permissions, outages and actual order changes. Explain why the 683-prediction experiment answers a different question.

## 5. Priorities for the remaining day

### Must fix

| Time | Task |
|---:|---|
| 20 min | Correct AI permissions and the opening-day claim. |
| 20 min | Correct VOL60, the IC weighting definition and the funnel count. |
| 25 min | Disclose the post-hoc selection rules and graph-universe bias. |
| 20 min | Rewrite the abstract and conclusion to qualify historical advantage, exposure attribution and causal language. |
| 20 min | Clarify bootstrap intervals, E4 and replay limitations. |

### Nice to have

- **20 minutes.** Replace the 15-day percentile comparison with the corresponding full-contest comparison. I verified that **five of 50 development seasons** achieved at least the replay’s +1.35-point improvement.
- **30 minutes.** Simplify page 4 and inspect the printed figures again.
- **45 minutes.** Rehearse the seven questions above, especially questions 2, 3 and 5.

**My final advice:** resist adding another experiment. The most interesting discovery in this project may be that your original definition of a useful feature was too narrow. You rejected an avoidance signal because the portfolio was long-only, then spent the final phase discovering the value of avoiding dangerous stocks. Recognizing that tension would demonstrate exactly the kind of reflective, iterative knowledge discovery I hoped this course would teach.