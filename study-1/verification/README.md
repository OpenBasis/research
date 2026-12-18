# Check the Study 1 results offline

From the Study 1 directory, run the following command with Python 3.10 or newer. It uses the Python standard library. No network, package installation, API keys or trading credentials are needed.

```sh
python3 -I -B verify.py
```

From another directory, give Python the path to [verify.py](../verify.py). Use a clean copy with the original file bytes. An archive avoids line-ending conversions by Git. Keep any new files and logs outside the study directory.

A successful run prints the number of verified files, the calculations below and a final confirmation. A mismatch produces an error and a nonzero exit code. The verifier checks all files against [SHA256SUMS](../SHA256SUMS), excluding the manifest itself and unlisted Finder metadata named `.DS_Store`. It rejects missing, extra or altered files and links. Check the release provenance separately. Someone able to replace the entire package could also change the script and manifest.

The check also verifies the design and input-index digests, matches the [829 original records](../data/RECORD.csv) to their listed counterparts, and checks the 61 unedited result files against the second submission. It checks historical references for withheld files. It cannot recalculate the hashes of absent bytes.

## Inspect the results

| Calculation | Baseline | Reserve | Difference |
| --- | ---: | ---: | ---: |
| Final value of one initial dollar | $1.2826 | $1.1799 | |
| Geometric annualized growth | 7.41% | 4.87% | +254.38 bp |
| Cumulative growth over the additional 2,121 hours | 0.476% | 0.850% | −37.45 bp |
| Fifth percentile of annualized growth across 1,000 paths | 6.72% | 4.52% | +219.83 bp |

Each gap uses the unrounded numbers. One basis point (bp) equals 0.01 percentage points.

### Balances and funding

[Equity data](equity.csv.gz) contains four original columns from the 30,504-row operating ledger. Each UTC label has one observation, from 23 June 2023 at 00:00 through 14 December 2026 at 23:00. The extract preserves the decimal strings and row order. The source ledger’s SHA-256 is `61c2646802b526af527a1dac9edc6f7edc3b01ff590a15375088c34fee0ecc93`.

| Field | Meaning |
| --- | --- |
| `utc` | UTC settlement label |
| `nav` | Baseline marked equity in USD at the end of the hour |
| `reserve_only` | USD value of placing all starting capital in the modeled reserve |
| `funding` | Net funding cash flow to the baseline for this hour, in USD |

Both portfolios began with $2 million before the first row. The [full-history chart](../results/figures/one-dollar.png) uses balances divided by that initial sum. To get annualized growth, raise the final ratio to the power `8760 / 30504` and subtract one. For the [added-period chart](../results/figures/extension.png), divide each balance by its own 17 September 2026 14:00 UTC mark and subtract one. Positions carried through the split. The added funding sum starts with the 15:00 UTC row.

The verifier also measures the largest peak-to-trough decline in baseline equity (0.594%), total net funding ($390,504.26), added-period funding ($20,218.61) and hours when portfolio funding was negative (3,521). The separate count of negative equally weighted market rates requires market data outside this extract.

### Resampling and stress cases

The [paired paths](../results/tables/bootstrap_paths.csv) give baseline and reserve annualized growth in `apy` and `floor_apy` as fractions. For the fifth percentile, interpolate 95% of the way from the 50th to the 51st smallest value in each sorted set of 1,000. Applying the same calculation to each path’s baseline-minus-reserve gap gives +200.01 bp. This answers a different question from subtracting the two marginal percentiles. A total of 59 paths triggered a halt.

The [stress table](../results/tables/stress_battery.csv) contains 672 conditional cases. The minimum `loss_trough_frac` was −15.55% from the scenario’s starting balance in a 30-day venue outage with zero recovery. The scenarios and resampled paths do not estimate live event probabilities.

## Scope

This check verifies file integrity and selected arithmetic on published simulation outputs. It does not regenerate the charts, retest the original market observations, replay trades or reconstruct the resampled paths. See the [study guide](../README.md) for source access and the limits of a full rebuild.
