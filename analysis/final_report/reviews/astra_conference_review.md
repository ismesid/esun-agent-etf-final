## 1. The verdict, and the paper I would actually want to accept

**As submitted, weak reject at ICAIF, borderline at a strong applied workshop. With a substantial rewrite, I would advocate acceptance at the workshop.**

The paper has something considerably more valuable than its authors seem to realize. Hundreds of papers can demonstrate that avoiding volatile stocks reduces downside exposure. Very few can reconstruct what an AI investment agent actually did during a live market crash, establish which components had any decision-making authority, reproduce its submitted orders, and examine an alternative intervention against the realized market path.

The strongest contribution is **an empirical investigation of the gap between predictive intelligence, decision authority, and realized portfolio outcomes.** The safety gate is the final experiment in that investigation. Its novelty as a portfolio strategy is limited.

What would make me accept it:

- The unusually detailed operational evidence. You can distinguish what the AI read, what it recommended, what the rules permitted, and what was actually traded.
- The willingness to report genuine negative results, including an unsuccessful competition entry and an AI component that became operationally irrelevant.
- A credible reconstruction of the deployed system, coupled with unusually transparent acknowledgment of historical data reuse.
- A finding that travels beyond Taiwanese equities. An agent's effectiveness depends on the decisions it is authorized and able to change.

What would make me reject it is the current ambition to establish approximately fifteen empirical conclusions in five pages. The reader encounters factor selection, gradient boosting, graph propagation, event studies, LLM forecasting, market stress, diversification, portfolio construction and counterfactual evaluation. None receives enough space to withstand specialist scrutiny. There is also effectively no positioning against prior literature.

**My proposed title**

*What Did the AI Actually Change? Auditing a Live Equity Fund Through a 24-Day Market Crash*

**My proposed one-sentence claim**

> In a live Taiwan-equity tournament, an event-driven AI overlay changed none of the audited orders, while a simple portfolio restriction consistently reduced historical downside participation and improved the contest replay by 1.35 percentage points, although most of that improvement was reproducible through lower exposure alone.

The final clause is important. I checked it against your saved outputs, and it materially changes how I would interpret the paper.

---

## 2. The best possible six-page version

I would abandon the Progress 1 → Progress 2 → Final chronology. That is an excellent structure for documenting coursework, but a weak structure for communicating a scientific finding.

Open with the outcome and the puzzle. A sophisticated automated fund lost approximately what its benchmark lost. Its AI component made no trading decisions. Why?

### Proposed structure

| Section | Approximate space | Purpose |
|---|---:|---|
| 1. Introduction and contribution | 0.5 page | State the puzzle, findings and relevant literature |
| 2. The deployed fund | 0.8 page | Contest constraints, data, F4, AI authority and execution |
| 3. What happened live? | 1 page | Performance, exposure, rank and decision audit |
| 4. Could better intelligence have helped? | 0.7 page | LightGBM, unrestricted event forecasts and stress prediction |
| 5. Changing the portfolio rule | 1.5 pages | Gate specification, historical evidence, controls and inference |
| 6. Replaying the crash | 1 page | Fidelity, attribution, exposure comparison and tournament implications |
| 7. Discussion, limitations and contributions | 0.5 page | General lesson, boundaries and required team information |

Use the sixth page. The current PDF leaves valuable explanatory space unused.

### Five exhibits I would build the paper around

**Figure 1 — The decision pipeline and its actual utilization.** Replace the factor funnel with the much more interesting funnel already available in `02_ai_decisions/outputs/step8_summary.json`.

Show 480 candidate stock-days → 407 with fresh evidence → 107 with primary-source evidence → zero qualifying material events → zero proposed interventions → zero changed orders. Show the 40 written assessment cards as a separate branch, since they are not necessarily a subset of qualifying announcements.

This is potentially your signature figure.

**Figure 2 — The live crash and the reconstruction.** Adapt current Figure 4. Mark the first 15 days as the audited reconstruction and shade the final nine days as the extended simulation. Identify the AI outage. Add a small inset containing the official result, E0, TAIEX and the sixth-place student cutoff.

**Figure 3 — What protection costs.** Keep the current capture plot, which is conceptually excellent. Make the F4-to-cash reference line more prominent. Add the contest replay as a fourth panel. That panel would make the paper substantially more intellectually honest.

**Table 1 — Does lower downside translate into winning more often?** Keep the primary estimates and intervals, but replace the less informative columns with season-level results. I obtained these directly from your existing `e3e4/*_daily.csv` and `*_seasons.csv` files.

| Period | Lower down-capture | Higher season return | Mean return difference |
|---|---:|---:|---:|
| Development | 33/50 | 28/50 | +0.08 pp |
| Seen 2025 | 8/10 | 4/10 | −0.09 pp |
| Locked 2026 | **7/7** | **3/7** | −0.19 pp |

That last row is more memorable than the bootstrap significance level. It captures the economic trade-off immediately.

**Figure 4 — The anatomy of the counterfactual.** Retain the waterfall, paired with a small distribution of all 50 development-season return differences over the full 24 days. Mark the contest result. Five of the 50 historical seasons achieved at least the contest's +1.35-point improvement.

Keep the required leaderboard screenshot as a compact inset. Move detailed graph and text methods, the complete factor funnel, E4 and most of E5 into supplementary repository material. Preserve one compact paragraph on each original mining modality if the course rubric requires it.

---

## 3. The strongest objections and what to do tomorrow

These are ranked by expected reviewer benefit per hour.

### 1. Is the gate doing anything beyond reducing exposure? — 30–60 minutes

**This is the most important additional analysis.**

Your own Figure 3 invites the question, but you never answer it for the contest.

I calculated a simple diagnostic using the development-period capture estimates. Scale F4's daily return by the ratio of gated to ungated development down-capture, approximately 0.922, and assign the remainder to zero-return cash. Compound those returns over the existing contest replay.

| Contest scenario | Return |
|---|---:|
| F4 simulation | −15.60% |
| Development-calibrated scaled F4 | **−14.38%** |
| Safety gate | −14.25% |

Approximately **1.22 of the 1.35 points** can be reproduced by this simple exposure adjustment. Matching the contest down-capture retrospectively gives −14.32%, within 0.07 points of the gate.

These are diagnostic return transformations, without lot rounding, additional trading costs or a fresh compliance simulation. They establish neither an executable alternative nor causal attribution. Nevertheless, they substantially weaken any claim of distinctive stock-selection skill.

Publish the comparison. Finding that most of the apparent rescue resembles ordinary exposure reduction makes the study stronger.

### 2. The counterfactual depends on one stock — 20 minutes

Your leave-one-down-day-out check addresses temporal concentration. The obvious concern is security concentration.

Unimicron contributed +2.02 points against a total improvement of +1.35. Removing that contribution arithmetically leaves approximately **−0.67 points**. Explicitly label this an attribution diagnostic, since a genuine exclusion experiment would change subsequent portfolio allocations.

Even better, show the four stocks identified in the earlier diagnosis, all already available in `extras/b_named4.csv`. The gate avoided Unimicron but initially allowed Chroma (2360), which subsequently fell 45.1%, and actually increased its initial weight.

That is a powerful antidote to hindsight storytelling.

### 3. The authors knew which stocks had crashed — 15 minutes

Unimicron was already explicitly identified in the mid-contest analysis. The safety rule was subsequently designed with knowledge of the crash.

Freezing the counterfactual before execution prevents iterative optimization of that particular replay. It cannot remove the information used in designing the intervention.

State explicitly that the replay is a **retrospective case study motivated by observed failures**. Give primary evidentiary weight to the historical capture results.

### 4. Multiple testing and practical significance — 20 minutes

Your `PLAN_v2.md` is more rigorous than the paper. Restore two important details.

First, the formal primary family consists of the two 2026 downside comparisons. Development and 2025 are supporting descriptive evidence.

Second, your pre-specified practical improvement threshold was **0.10**. The gate's 2026 estimate of 0.119 has a 90% interval of [0.069, 0.166]. The interval includes improvements below your own threshold.

Report this prominently. Holm correction addresses the specified hypothesis family, leaving the broader research process exploratory. A code hash cannot restore an unseen evaluation sample.

### 5. The replay is presented as more exact than it is — 20 minutes

Distinguish three separate achievements:

- Archived-state decision reproduction succeeded on 15/15 trading days.
- Independently simulated holdings differed on 14/15 days because a small settlement discrepancy propagated through subsequent orders.
- The final nine days used subsequently retrieved official data, with monthly revenue frozen at the November 16 information set.

The NAV discrepancy is reassuringly small. Reporting the holdings discrepancy will make sophisticated readers trust you more.

### 6. Rank, luck and benchmark selection — 20 minutes

Use three comparators for three different questions.

- **E0** measures the incremental contribution of the deployed tilt under matching portfolio constraints. It holds 22 stocks selected from 150.
- **TAIEX** gives broad market context. Report the 0.90-point underperformance without defensiveness.
- **The student qualification cutoff** measures tournament success.

The sixth student finished at −9.70%. The gate still misses qualification by approximately **4.55 points**. This is economically more informative than moving from 117th to approximately 89th.

Also acknowledge that the daily top-50 median is a changing, outcome-selected population. It cannot identify the strategy or skill of a fixed group of successful competitors.

---

## 4. The idea that could make this memorable

**Measure the opportunity to intervene before measuring an agent's intelligence.**

You have the ingredients for a particularly good miniature case study. On the opening day, the event system reviewed 12 relevant documents for Unimicron and 11 for Nan Ya. Neither had primary-source evidence in the input that could authorize intervention. Those are precisely the two names the quantitative gate subsequently blocked.

The AI and the gate were addressing fundamentally different hazards. One was authorized to respond to documented corporate events. The other responded to statistical market exposure.

This is an honest and generalizable observation about agent design. A perfectly accurate classifier of qualifying announcements would still have had no qualifying event on which to act in those cases.

I would frame the discussion around three questions that future agent designers should answer before deployment:

1. How frequently will the conditions permitting intervention occur?
2. When they occur, does the model have useful information?
3. When an intervention is executed, does it materially affect the objective?

Your study provides unusually good evidence for the first, inconclusive evidence for the second, and a retrospective alternative for the third.

I would resist calling this a general failure of LLM investing. The deployment primarily demonstrates a mismatch between the risk encountered and the authority granted to the agent.

---

## 5. Exact sentences I would change

**“Among everything we submitted or could have submitted, F4 with the safety gate gives the best result.”**

Delete. The comparison set is undefined, and several alternatives remain untested on the contest path.

**“Our benchmark E0 is the same engine with no tilt, i.e. a cap-weighted portfolio of the same 150 stocks.”**

Materially misleading. E0 is a constrained 22-stock portfolio drawn from the eligible universe. This distinction matters for interpreting every capture result.

**“Decision rules and wordings are written and committed before results are seen; walk-forward estimation only; every comparison is counted and corrected; deviations are logged; any design flaw goes through a revised plan and a second independent review before re-running.”**

The universal claims are indefensible given the exploratory analyses. Describe the specific frozen primary comparisons and documented deviations.

**“Outcome D, written in advance: the long–short spread was +0.15% a day (90% CI −0.40 to +0.68, permutation p = 0.31) on 862 of 1,053 units; 0.00% after industry adjustment.”**

The supporting README distinguishes 862 completed predictions from **683 evaluable observations**, including 340 positive and 136 negative predictions. Use the correct denominator.

**“Holding more names is no defence; which names we hold is.”**

E5 does not manipulate portfolio size. Its conditional effective-number calculation cannot establish the marginal benefit of additional holdings.

**“The layer also failed from 12 Nov (time-out, then API quota), with no effect because it had never acted.”**

Previous inactivity cannot establish what a functioning system would have done during the outage. Report the fallback behavior and observed order equality.

**“In backtest F4 won 60% of seasons with a payoff ratio of 1.49: the strategy was not broken, the season was an outlier.”**

An unusual market realization and strategy deterioration can coexist. Say that the observed underperformance was compatible with historical variation.

**“A one-line safety gate lowered down-capture in every period we tested and, in the real contest, would have lost 1.35 points less.”**

Replace the final clause with “improved the retrospective 24-day simulation by 1.35 percentage points.”

---

**My recommendation for the remaining day:** spend the first two hours incorporating the exposure comparison, season-level counts, counterfactual limitations and practical threshold. Then rebuild the abstract, introduction and figures around the decision audit. Leave the locked evaluation untouched.

The paper becomes much more compelling when it allows its strongest apparent success to be questioned. A team that can explain precisely why its AI did nothing, and why its proposed rescue may mostly reflect ordinary exposure reduction, has learned something worth publishing.