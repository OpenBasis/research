# Evidence by review criterion

Read the [study](REPORT.md) alongside its [sealed tests](../DESIGN.md) and [review record](../audit/README.md). The tests apply to the original submissions. The [publication notes](../PUBLICATION-NOTES.md) explain differences between the research archive and the files here.

## Trace the two figures

The [hourly extract](../verification/equity.csv.gz) contains the 30,504 UTC timestamps, strategy equity (`nav`), all-reserve equity (`reserve_only`) and portfolio funding (`funding`). The [diagnostics](../code/diagnostics.py) check the two equity series against the arrays used by the [plotting script](../code/figures.py). The [verification guide](../verification/README.md) explains how to check the calculations on the released data.

| Figure | Calculation |
| --- | --- |
| [What one dollar became](figures/one-dollar.png) | Divide each balance by the initial $2,000,000. The final values round to $1.2826 and $1.1799. The first row already includes the first modeled hour. |
| [Added period](figures/extension.png) | Divide each balance by its own value at 17 September 2026, 14:00 UTC, then subtract one. The next 2,121 hours added 0.476% and 0.850% cumulatively. The original positions continued across the split. |

Annualize the full return with `(ending balance / initial balance) ** (8760 / 30504) - 1`. To check the reported gaps, subtract the reserve return from the strategy return before rounding and multiply the decimal difference by 10,000. The full-period gap is +254.38 basis points annualized. The added period's gap is −37.45 basis points cumulative.

## Trace the results

| Claim | Evidence and calculation |
| --- | --- |
| Changes on the original dates | Compare `archived` with `refreshed_overlap` in [windows](validation/windows.json). The [input comparison](validation/vintage_fields.json) identifies the revisions. |
| Funding paid in 3,521 hours | Count negative `funding` entries in the hourly extract. The 3,655 hours in `negative_funding_hours` in the [decomposition](tables/decomposition_2m.json) describe the equally weighted market rate. The [driver](method/run_all.py) computes that statistic from both asset rates. Recomputing it requires the original market inputs. |
| Added-period price loss | The [price attribution](validation/exposure.json) separates changes on unmatched ETH from the matched positions in `price.extension`. Compare the sum before rounding with `extension.streams_usd` in [windows](validation/windows.json). See the [exposure calculation](../code/checks/exposure.py). |
| Reserve limitations | In [source checks](validation/source_clock.json), `reserve_diagnostics` compares rate fields and the $2 million case’s top-ups with earlier liquidity snapshots. The [appendix](DATA_APPENDIX.md) explains why those observations cannot confirm settlement. |
| Fifth percentiles and 59 halted paths | Use the [paired results](tables/bootstrap_paths.csv). Compute each return column’s fifth percentile separately, then the fifth percentile of row-wise differences. Count paths where `halts` is positive. [Halt histories](validation/exposure_halts.csv) document the trading pattern. |
| Largest stress loss | Check the minimum of `loss_trough_frac` in the [scenario table](tables/stress_battery.csv) against the [family checks](validation/family_checks.json). The F4 trough is measured from that case’s anchor. |
| Alternative returns | The [benchmark table](tables/benchmarks.csv) compares returns over each shared interval. Use `benchmark_intersections` in [source checks](validation/source_clock.json) for the timestamps. |

## Review tests

| Test | Inspection path |
| --- | --- |
| S1 · Data | [Registry](../inputs/registry/sources.json), [data access](../DATA.md), [clock checks](validation/source_clock.json), [coverage and gaps](DATA_APPENDIX.md) |
| S2 · Mechanics | [Accounting](../inputs/control/study/engine/accounting.py), [truncations](validation/prefix_tests.json), [trajectory checks](checks/updated/summary.json), [final balances](validation/windows.json) |
| S3 · Transfers | [Interpolated and discrete timing](validation/timing_seconds.json), [attempts and refunds](checks/updated/transfer_runs.csv), [sample limitations](DATA_APPENDIX.md) |
| S4 · Stress | [Scenarios](../inputs/control/study/engine/scenarios.py), [case register](tables/stress_battery.csv), [selected events](validation/event_selection.csv), [Hyperliquid notices](validation/notice_reconciliation.csv), [Arbitrum records](../inputs/registry/census.json), [down shocks](validation/exposure_down.csv) |
| S5 · Economics | [Driver](method/run_all.py), [years](tables/per_year_2m.csv), [regimes](tables/per_regime_2m.csv), [reserve](tables/floor_baseline.json), [path comparisons](checks/updated/f7_paths.csv), [price split](validation/exposure.json) |
| S6 · Capacity | [Base grid](tables/capacity_base_runs.csv), [actual decisions](checks/updated/capacity_summary.csv), [extension](validation/extension_limits.json) |
| S7 · Comparisons | [Signed gaps](tables/benchmarks.csv), [comparison windows](validation/source_clock.json) |
| S8 · Sensitivities | [Variants](tables/sensitivities.csv), [F6 scope](../DESIGN.md) |
| S9 · Reproduction and record | [Seal](../SEAL.md), [source and environment](../SOURCE.md), [control](validation/control.json), [release checks](../verification/README.md), [findings and responses](../audit/README.md) |

The [supplementary checks](../code/checks/supplementary.py) instrument a copy of the engine in memory. The [source checks](../code/checks/sources.py) reconcile the two feeds and compare reserve fields. Many of these procedures require the archived inputs. The [reader check](../verify.py) tests selected calculations on the distributed outputs. See the [data guide](../DATA.md) before attempting further reproduction.
