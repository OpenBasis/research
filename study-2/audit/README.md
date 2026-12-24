# Study 2 · Review record

**1 round · 5 findings addressed**

**Round 1 passed on 22 December 2026 UTC.** The revised submission met all nine [sealed criteria](../DESIGN.md). The review identified five minor findings and no major or blocking findings. We examined all five, accepted the limitations described below and retained the calculations. Under the sealed rules, the PASS closed the review.

[Study overview](../README.md) · [Report](../results/REPORT.md) · [Verification guide](../verification/README.md) · [Publication notes](../PUBLICATION-NOTES.md)

## How we reviewed the study

At OpenBasis, we assigned separate roles for preparing and reviewing the study. Our team examined the first version (`a2c2d34`). We then corrected how we reported trading costs during halts and added the missing comparisons for delayed transfers.

Our internal technical review produced the study’s only written verdict, a PASS on the [revised submission](../PUBLICATION-NOTES.md) (`21e72e5`). An external quantitative specialist then examined and approved that review. The PASS covers the research we submitted. We prepared the working paper and website afterward.

We asked for specific checks on the earlier corrections. One step took place out of order. The reproduction guide was opened before the test plan was saved. It described the earlier corrections but contained no portfolio results or verdict. The first inspection of the code, findings and simulation outputs came after the plan was saved.

## What changed before submission

OpenBasis recorded the [design](../DESIGN.md) as the sole file in the first private revision on 22 December 2026 at 05:58:17 UTC. The [seal record](../SEAL.md) describes what the local history can establish. The team knew the Study 1 results, including the loss on uncovered staking rewards, before the design. The first Study 2 portfolio runs followed the seal.

Two reporting problems in `a2c2d34` were corrected before formal review.

1. **Charges through a halt.** The first version began looking for the peak at the first simulated close. When trading halted in that hour, the cost interval was empty. The report showed zero charges in 700 outage cases even though the ledger had charged the trades. The correction included the preceding history. First-hour charges ranged from $931.80 to $1,286.39. The review reconciled all 700 outage halts and 59 resampled halts.
2. **Transfer comparisons.** The revised report matched each alternative transfer with the two-hour case using the same policy, opening state, shock and horizon. The review checked [280 comparisons under a common price shock and 112 comparisons at registered dates](../results/transfer_comparisons.json). One of 17 dates left only 63 hours and was ineligible. An inherited July 2025 starting point falls 22 hours after the documented incident hour. These are conditional scenarios.

The correction at `6cd7357` changed measurement and reporting. Of the 8,768 earlier outputs, 8,765 stayed byte-identical. Three changed and one comparison file was added. Trading decisions, annualized returns and the primary decision remained unchanged.

A separate diagnostic initially checked ETH backing at the close instead of the two decision points. The corrected check retained the closing flags and reconstructed those points. Two attempts to mix different source revisions stopped at an identity check. OpenBasis rejected both attempts and repeated the builds from the single submitted revision. A later check tried to write a receipt to the same name as its result. Repeating it with separate names reproduced the result.

## How the calculations were checked

The review verified the submission inventory of 19,355 files before and after the work. Starting from the prepared Study 1 data, it ran the submitted implementation once across 8,736 cases. The 8,769 outputs matched the revised preparation inventories and both complete OpenBasis verification builds byte for byte. Separate calculations from saved balances and input records checked selected results. Those checks did not recreate the entire engine or regenerate the Study 1 inputs from scratch.

All nine criteria below were satisfied. A technical pass concerns the tests and records. The economic comparison has separate [decision rules and results](../results/decision.json).

| Criterion | Evidence examined and outcome |
| --- | --- |
| S1 · Data | Checked 829 reference files, 659 inputs, 76 refreshed outputs and all 13 registered reference digests. Matched the 30,504-hour record and identified the three missing funding hours. Daily depth and open interest stop on 3 April 2026. |
| S2 · Mechanics | Matched all 1,681 baseline comparisons, ran 82 supplied tests and 18 additional challenges, and checked holdings and cash flows. No unsupported sale proceeds were found. See M01, M02 and M04. |
| S3 · Transfers | Checked the four pending transfer slots, funding limits, 182 matched credits, gas, retries and refunds. A full queue returned principal without using up a scheduled failed transfer. |
| S4 · Stress | Examined 2,688 common cases and 2,016 cases with starting points selected by the variants. The largest common outage loss was 15.5667% for the hedge and 15.5525% for the baseline. All required limits held. See M03. |
| S5 · Main comparison | Recomputed growth directly from ending balances. The daily hedge led by $23,734.60 and 28.45 basis points annualized. All ten tests passed. An artificial one-cent shortfall failed the return test as required. |
| S6 · Capacity | Checked $500,000, $2 million and $5 million, size and collateral limits and unfilled orders. At $2 million the model filled 974 of 1,270 positive hedge signals. Actual execution remains untested. |
| S7 · Comparators | Recomputed six rate comparisons using their respective dates. The hedge trailed sUSDe over its shorter available history. See M05. |
| S8 · Robustness | Checked all seven sensitivity tests and the common draws on 1,000 resampled paths. The hedge trailed on 313 paths. Its fifth percentile exceeded the baseline’s by 45.74 basis points, while the fifth percentile of matched differences was −40.23 basis points. |
| S9 · Reproduction | Checked the seal, revision order, preserved failures, corrected inventories, source identities and rebuilds. The same machine, software and prepared inputs were used throughout. See M05. |

## The five findings and OpenBasis’s responses

All five are minor. “Addressed” means that OpenBasis examined the evidence and recorded a response for each item. No change to the submitted implementation followed the verdict. These identifiers belong to Study 2. Study 1’s M01 concerned the price effect of unhedged rewards.

### M01 · A closing balance can miss an earlier threshold crossing

The supplemental check first selected cases that had crossed the backing threshold at a close. A temporary crossing that cleared before the close could escape detection. One cancellation category also combined several causes. The review scanned all 8,736 saved cases. It found no case with a crossing before action or execution and no flagged close anywhere in that case. It found no cancellation caused by the pre-execution threshold in the combined category.

**Response.** OpenBasis accepts that the case-level screen cannot rule out every transient crossing within cases already flagged. Future checks should record both decision points directly and separate the causes of cancellations.

### M02 · Rounding changed hedge timing in three resampled paths

Small errors accumulated when the model derived ordinary ETH balances by subtracting reward balances from totals. At high simulated ETH prices, those errors exceeded the $0.00000001 backing threshold on paths `F7_0344`, `F7_0476` and `F7_0541`. For each of the two policies with the hedge enabled, the model skipped 87 midnight decisions and canceled two orders across those paths. Two fills appeared to cross the threshold at the close. In both cases, the balances satisfied the rule at the observation and immediately before execution.

**Response.** The code applied the sealed threshold. The historical path showed no such timing change. OpenBasis retains the simulated decisions. The study did not rerun those paths with different arithmetic, so the return effect of changing the calculation is unknown. Future work should consider tracking ordinary balances directly.

### M03 · The choice of starting mark changes the reported drawdown

For one 30-day outage with zero recovery, the decline measured only from closes after the shock was 0.08475%. Including the last mark before the shock raised it to 15.56666%. The original comparison table included only the first drawdown field. The binding test used the lowest return relative to the starting mark, −15.56666%.

Two other summaries could miss a delayed margin credit during a screened purchase or a liquidation charge at the time of a halt. No delayed-route case had a screened purchase, and no case had a liquidation.

**Response.** OpenBasis uses the loss from the starting mark for the outage comparison. Future reporting should show both drawdown windows and list delayed credits and liquidation charges separately.

### M04 · The sizing search has no guarantee of finding the largest safe order

The hedge tests the full capped order first, then searches smaller lot counts by halving the interval. The ordinary loss test has a small tolerance that the trial hedge lacks. Under some conditions a smaller trial could fail while a larger one passes.

**Response.** The search follows the design. The effect of adding a short depends on both spot and futures prices. A comparison of ETH quantities alone cannot determine the direction of the change in dollar exposure. The review demonstrated no affected measured case. OpenBasis makes no claim that the chosen order was the largest possible. A future test could compare the search with every small lot count.

### M05 · One computing environment and two ways of compounding

The full rebuilds shared one machine, one software environment and one prepared input set. The passive reserve rate differed by about 0.0000000000000025 in decimal units when computed by multiplying growth factors and by summing their logarithms.

**Response.** The difference did not change either reserve comparison. OpenBasis limits its repeatability claim to the recorded environment. The [verification guide](../verification/README.md) lists the calculations readers can check. The original market captures and prepared inputs needed for a full replay remain private.

## Publication clarification and record identifiers

During publication preparation, OpenBasis found a discrepancy in the software versions named in the original review’s discussion of limitations. It listed NumPy 2.4.4 and Numba 0.65.0. The dependency lock and the review’s execution record both identify **NumPy 2.2.6 and Numba 0.61.2**. The runtime check recorded a match for all 20 packages. This clarification corrects the description of the run. It leaves the verdict, five findings and calculations unchanged.

The project retains the original submission, technical verdict, test expectations and supporting records. The [publication notes](../PUBLICATION-NOTES.md) explain the material withheld from the release and the limits on verification. The following SHA-256 identifiers allow comparison with an original if available. A digest alone cannot establish the contents or date of a private record.

| Record | SHA-256 |
| --- | --- |
| Submission manifest | `878606b7940cfd8a57c21ee75360fceffafa9f802801602d4a7cfa4dd8e6fec1` |
| Test expectations | `953a765ba41334cffa6b3451e5a9bab9e565bfe41bc9557c4b2076feee595549` |
| Technical verdict | `9ac46c2488cd7dc64c96520bb3118dede8c88a5ed7b72b45279fe7cbd44bcd4f` |
| Rebuilt output inventory | `2a688d5966368daed999528a206a0def811a765754751744106ee73aa4257664` |
