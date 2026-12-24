# Check the staking hedge results

Run from the study directory with Python 3.10 or newer. The check reads only local files, uses the standard library and writes no results.

```sh
python3 -I -B verify.py
```

From the shared repository root use `python3 -I -B study-2/verify.py`. Preserve the complete file list and original line endings when extracting the archive. The checker rejects unlisted files, including hidden files added by the operating system, and symbolic links. If a check fails, keep the error and retry from a clean extraction. Compare the downloaded archive with the release digest before running code. A checksum inside a modified archive cannot establish its origin.

## What should come out

| Question | Expected result |
| --- | --- |
| Did the hedge match the baseline after modeled costs? | A 7.4100% and B 7.6945% annualized on $2 million. B led by 28.45 basis points. |
| Where did the difference arise? | B finished $23,734.60 ahead. The final 2,121 hours contributed 76.11% of that difference. |
| How much ETH exposure remained? | Mean absolute unmatched ETH value fell from 0.753853% to 0.003904% of portfolio value, a reduction of 99.48%. |
| Did B always lead? | B trailed in 313 of 1,000 paired resamples. The fifth percentile of the B minus A difference was −40.23 basis points. Subtracting each book's separate fifth percentile gives +45.74 basis points. |

An exit code of zero means the stored files and arithmetic passed the checks below. The program uses saved measurements and reported flags. A separate simulation would require the [frozen inputs](../DATA.md) and runtime described in the [source guide](../SOURCE.md).

## How to trace the calculation

1. **File identity.** [verify.py](../verify.py) reconciles the study directory to its top-level checksum file. It checks the [study design](../DESIGN.md), 27 exact copies from the reviewed source tree and 22 products against the original [product inventory](../data/products.json). It checks compressed items after decompression. The [source map](../data/source.csv) includes the five original documents retained privately. A hash makes a byte comparison possible when both versions are available. It cannot verify a withheld file on its own.
2. **Balances.** The verifier starts with the 8,736 rows in [measurements.jsonl.gz](../results/measurements.jsonl.gz). It sums eleven signed dollar contributions for each row and checks the result against ending value less opening value. It also sums the four cost entries. It compares reported cumulative returns with ending value divided by opening value less one. For each full-length series it raises that ratio to the power 8,760 / 30,504 before subtracting one. It cross-checks the [case table](../results/cases.csv), ticket counts and [1,681 baseline comparisons](identity.jsonl.gz).
3. **Contrasts.** The program subtracts matched rows for B−A, C−A, D−C and D−B, then calculates (D−C)−(B−A). It compares the results with all 1,680 sets of [differences](../results/contrasts.jsonl.gz) and checks the [seven sensitivities](../results/sensitivity.json). Policy-specific stress anchors do not enter those paired differences.
4. **Tails and stresses.** It rebuilds means, quantiles and sign counts for the reported [path distributions](../results/paths.json). It compares group counts, worst troughs, worst terminal returns and incident counts for [42 stress groups](../results/stress.json). For the [392 transfer comparisons](../results/transfer_comparisons.json) it checks paired openings, anchors, assets and overlay hashes, then recomputes return and value differences.
5. **Historical support.** The program checks comparator spreads, continuous period returns and the closing balances for all four policies. It reads the [hourly A and B values](../results/equity.csv.gz) to check the split and end balances and peak drawdowns. It reconciles executed hedge units against [historical signals](tickets.csv).
6. **Decision.** It checks the ten tests in [decision.json](../results/decision.json) using the supplied full-history growth, exposure, participation, reserve, path, safety and drawdown measurements. The growth condition uses the unrounded values and terminal ordering. Numeric tolerances for arithmetic reconciliation do not grant a return allowance.

## Recreate the headline by hand

At the last observation A held $2,565,275.0906765047 and B held $2,589,009.6892685872. Use the same $2 million denominator for both. Multiply the difference in annualized returns by 10,000 to get basis points. At hour 28,382, the last mark before the extension, the difference was already $5,669.33. Subtract it from the final difference before calculating the extension's share. No portfolio resets at that mark.

For the resampling comparison use rows with `kind=path` in [cases.csv](../results/cases.csv). Pair A and B on the same `case`. Sort the 1,000 differences in `growth`. The fifth percentile lies 95% of the way from the 50th to the 51st observation in ascending order. Sorting each book before subtracting answers a different question.

## What remains untested here

The published files do not contain the complete raw feed, full trading panel, every intrahour assumption or hourly state and execution arrays for all cases. The verifier cannot reconstruct the actual fills, detect all possible input or implementation errors, establish live liquidity or determine what returns a future hedge would deliver. The original [technical review](../audit/README.md) covered a separate, larger submission.
