# TA review — Team 07 Final Project Report

## 1. Honest grade impression

**Current grade: A− (approximately 88–91/100). Potential after revision: A to A+ (93–96).**

I read the HTML, inspected all five rendered PDF pages, and compared the report with the underlying research notes and experimental results.

My impression is that this team has done considerably more data mining than the report currently demonstrates. The research maturity is unusually high for a course project. The presentation of that research is less impressive than the research itself.

### Three things driving the grade up

1. **Genuine knowledge discovery.** You began with return prediction, discovered a prediction–implementation mismatch, investigated a disappointing deployment, and formulated a different learning objective. That is an excellent intellectual journey for a Data Mining course.
2. **Experimental discipline.** Point-in-time reconstruction, temporal validation, multiple-testing corrections, placebo experiments, frozen decision rules and explicit acknowledgment of hindsight are exceptional at this level.
3. **Honest reflection.** The AI changed zero orders. The sophisticated model lost to a simple one. Most of the apparent improvement could be replicated by reducing exposure. These findings make me trust the team.

### Three things driving the grade down

1. **The actual mining process is compressed beyond recognition.** The four selected features receive less explanation than the retrospective performance of two individual stocks.
2. **The report reads increasingly like a quantitative finance investigation.** Pages 3–5 devote enormous attention to exposure, capture ratios and return attribution. A professor could reasonably ask where the representation learning, feature selection and data-quality discoveries went.
3. **Too many experiments compete for attention.** P1–P2, P9–P12, 01–06, E1–E5, A, P1–P2 again, C1–C2. I understand the research individually, but the report makes me reconstruct its hierarchy.

The competition result itself would barely affect my grade. The quality of your investigation into that result matters much more.

---

## 2. Where the data mining is invisible

### A. Data understanding and preprocessing — your biggest missed opportunity

Section 2 contains excellent discoveries, but presents them as three compressed observations. I would turn them into a small **“What changed after inspecting the data?”** table.

| Initial assumption | What inspection revealed | Final decision |
|---|---|---|
| Today's largest stocks represent historical opportunities | 59/150 stocks from 2018 disappeared from today's list. Annual historical return fell from 26.0% to 12.8% after reconstruction. | Rebuild the universe annually |
| News timestamps represent local publication time | 29 matched articles showed a median eight-hour discrepancy | Convert UTC and enforce availability cutoff |
| Each revenue article is an observation | One TSMC announcement became four apparent events | Merge reports referring to the same event |
| Supply-chain relationships provide sufficient coverage | 83/150 companies had no neighbours | Combine five graph relations |

This is immediately recognizable as data mining. It demonstrates that **the team changed its representation of reality after examining the data.**

Sources: `analysis/progress_report_1/簡報內容_詳細版.md`, especially slides 3–6, and `research/04_text_mining/README.md`.

Add two sentences on missingness and stale data. Your earlier notes describe excluding newly listed stocks, treating revenue older than 75 days as missing, and renormalizing available factor weights subject to minimum coverage. These decisions deserve space.

One accuracy correction matters here. The approximately 50% timing inflation was measured on **simulated data**, according to the text-mining README. The current wording implies an empirical result from real news.

### B. Feature engineering and selection — show me one feature

The most frustrating sentence in the report is the one compressing 271 factors into four.

I want to understand how a raw observation becomes a model input.

A compact table would do more than another paragraph of statistical terminology.

| Selected feature | Construction / interpretation | Weight |
|---|---|---:|
| Dividend yield | Cash dividends relative to price | 30% |
| Foreign ownership | Fraction held by foreign investors | 25% |
| CNTD60 | Fraction of rising days minus fraction of falling days over 60 days | 24% |
| Revenue surprise | Standardized year-over-year revenue growth | 21% |

Then explain why ranks were used, how weights were estimated, and what happens when a feature is missing.

More importantly, **show one rejected feature**. Your factor-selection notes contain an excellent example. Sixty-day return skewness was statistically significant but primarily identified stocks to avoid. Buying its highest-ranked stocks lost money after costs.

That distinction between predictive association and usefulness under the decision constraint is graduate-level material.

Explain the actual selection logic with three details currently missing:

- Holm correction for prior hypotheses and Benjamini–Hochberg for mined candidates.
- Repeated selection with consistent direction in at least five of seven yearly blocks.
- Incremental information and profitability among the stocks actually purchasable.

Source: `因子篩選_方法說明.md`, §§3–6.

### C. Graph and text mining — currently they feel like extracurricular work

Section 3.4 consists of one sentence. This undersells an entire teammate's contribution.

**Graph mining:** Give a miniature directed example showing how a customer's recent market-adjusted return becomes a supplier's feature. Include the result that the five-day customer signal was informative while the one-day and twenty-day versions were weak.

Even better, mention that extending the historical graph reduced the estimated coefficient from 0.0163 to 0.0117. Explain that the five-day window was proposed after earlier experiments. This demonstrates sensitivity to representation and research choices.

Source: `research/05_graph_mining/圖探勘_圖譜有效性報告.md`.

**Text mining:** Use the real extraction mistake documented in `research/04_text_mining/README.md`.

> “TSMC September revenue rises 54%, benefiting supplier X.”

The original parser could assign 54% growth to supplier X. The revised parser restricted extraction to text following the target company's mention.

That single example teaches entity attribution, numerical extraction and error analysis remarkably efficiently.

For the reported −0.83% announcement effect, include **489 estimation events but only five out-of-sample events**. Exchange notices are themselves triggered by abnormal trading, so the association may reflect price reversal rather than information in the text. That is an excellent methodological observation currently missing.

### D. Model comparison — make Figure 2 your intellectual centerpiece

The current Figure 2 has the right idea. The underlying results support a much more interesting comparison.

| Model | Rank IC | Seasonal turnover | Cost | Net return |
|---|---:|---:|---:|---:|
| F4 | .051 | 1.35 | 0.25% | 1.99% |
| LightGBM | .055 | 5.89 | 1.58% | 0.38% |
| Ensemble | **.064** | 3.35 | 0.84% | 1.38% |
| Slower LightGBM | — | 1.53 | 0.30% | 1.24% |

Sources: `research/03_model_experiments/reports/MODEL_EXPERIMENT_RESULT_v1.md`, §§2–3, and `MODEL_EXPERIMENT_RESULT_v2.md`, §2.

The ensemble is particularly valuable. **The best ranking model still produced an inferior portfolio.** The slower LightGBM then tests your proposed explanation by reducing turnover.

Also acknowledge that even adding approximate costs back gives LightGBM 1.96% against F4's 2.24%. Costs explain much of the gap, but the portfolio construction itself may also matter.

### E. Evaluation — demonstrate the procedure visually

The most valuable overlooked result is hidden in the v1 model report, §3.4.

Annual walk-forward feature selection produced:

| Test year | Selected features |
|---|---|
| 2020 | None, fallback |
| 2021 | Foreign ownership |
| 2022 | Foreign ownership, revenue, trend |
| 2023 | Revenue, trend fit, foreign ownership |
| 2024 | Dividend yield, revenue, momentum |

A tiny feature-by-year heatmap would demonstrate why the fixed F4 advantage of +0.71 points shrank to +0.25 under historical reselection.

This is a beautiful example of **selection instability and hindsight bias**. It deserves more prominence than several of the final-phase experiments.

Also explain the expanding training window, annual retraining and 21-trading-day separation in the ML comparison. Describe the 2026 freeze separately. The former controls temporal leakage. The latter limits further researcher adaptation.

### What I would cut

- Shorten the abstract to approximately 135 words.
- Remove the leaderboard screenshot. Keep the official result in bold.
- Compress §3.6 and §4.3 substantially, retaining the AI audit, masking failure and primary prediction experiment.
- Reduce E4, margin-balance results and peer-ranking speculation to one sentence each.
- Remove Figure 5 if necessary. Its attribution is already explained in the text.

Use the sixth page. You have earned it.

---

## 3. Ideas that would make this report memorable

### ★ My favourite — “Three times the data changed our minds”

A highlighted box in the reflection section.

| What we believed | What the data showed | What we learned |
|---|---|---|
| Better ranking predicts better portfolios | Ensemble had the highest IC but earned less than F4 | Evaluate the entire decision pipeline |
| Foreign ownership makes stocks vulnerable | Safety IC changed from −.099 to −.004 after controls | Investigate confounding |
| Adding AI gives the system adaptability | 480 candidate stock-days led to zero interventions | Measure opportunities to act before measuring intelligence |

**Cost: 30–45 minutes. Benefit: exceptionally high.**

This would be the part I remembered when grading the next twenty reports.

### ★ Use the existing E1 figure

`analysis/final_report/figures/paper/f03_e1.png` is arguably your best unused figure.

It shows features moving in return–safety space after controlling for size and beta. The orange foreign-ownership arrow visually communicates confounding better than the current paragraph of coefficients.

**Cost: 20–40 minutes. Benefit: very high.**

### A different kind of pipeline figure

The existing `f00_pipeline.png` summarizes chronology. I would instead draw three parallel rows:

**Raw data → representation → hypothesis → validation → deployment decision**

Tables lead to F4, graphs lead to research-only features, and text leads to risk disclosure. This makes rejection an explicit outcome of knowledge discovery.

**Cost: 1.5–2 hours. Benefit: high**, particularly for the presentation.

---

## 4. Sentences that would confuse a TA

| Current wording | Suggested replacement |
|---|---|
| “Each of 271 candidate factors becomes a daily cross-sectional percentile rank, rescaled to a z-score.” | “Each day, we rank eligible stocks separately for each feature and standardize the ranks so that differently scaled variables can be combined without extreme values dominating.” |
| “60-day trend (count of up days)” | “60-day trend, measured as the fraction of rising days minus the fraction of falling days.” |
| “Each round was pre-registered, its plan and code frozen by SHA-256, and evaluated once on sealed 2020–24 seasons (48).” | “We froze each comparison before opening its results. The 48 historical seasons had already informed earlier research, so these comparisons retain selection bias.” |
| “The primary estimand is ΔC−, the cut in down-capture versus F4, pooled over all days of a period.” | “If the benchmark loses 10% across falling days and our strategy loses 8%, its down-capture is 0.80. We test how much each modification reduces this ratio relative to F4.” |
| “The surprise was exposure: realized β was 0.863…” | “Our portfolio was less sensitive to market movements than expected. Its estimated response to a 1% benchmark move was 0.86%, compared with 1.14% historically.” |
| “Outcome D, written in advance…” | “The prediction experiment was inconclusive under our predefined decision rule.” |
| “Replaying the contest exactly before changing anything turned a story into a measurement.” | “Reproducing all 15 audited order sets gave us a credible baseline for measuring the modification.” |

Three additional clarity issues:

- Distinguish **17 submission runs, 15 audited trading days and 24 contest days**. The mid-contest README does not establish 17 as the full-contest submission count.
- Explain why the earlier comparison has 48 seasons and E3 has 50. The season-start conventions differ.
- Retire P1/P2 as progress-report abbreviations wherever possible. Their reuse as strategy identifiers is genuinely confusing.

---

## 5. Prioritized to-do list

| Priority | Revision | Hours |
|---|---|---:|
| 1 | Correct timing, feature definitions, submission counts and evaluation wording | 0.75 |
| 2 | Add the EDA/preprocessing discovery table | 1 |
| 3 | Add feature construction, selection rules and a rejected example | 1.25 |
| 4 | Expand the model comparison with ensemble, costs and slower LightGBM | 1 |
| 5 | Add the three-lessons reflection box | 0.5 |
| 6 | Insert the existing E1 confounding figure | 0.5 |
| 7 | Add graph and text worked examples | 1.25 |
| 8 | Add the walk-forward selection heatmap | 1.5 |
| 9 | Compress secondary experiments and simplify terminology | 1.5 |
| 10 | Reprint, check six-page layout and verify every numerical claim | 1.5 |

**Total: approximately 11 hours.** Reserve the remaining time for presentation preparation and independent proofreading.

My strongest recommendation is to keep your title, competition narrative and honest negative findings. Preserve the course structure. Spend the additional page showing **how you discovered what you know**.

That is the difference between a competent competition report and a memorable Data Mining final project.

All recommendations above use existing material. I made no file changes and did not rerun the locked evaluation.