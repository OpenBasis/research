# What the simulation assumes

**Historical simulation · 23 June 2023 to 14 December 2026 UTC** · [Review record](../audit/README.md)

Round 1 failed. Round 2 passed on the revised submission. OpenBasis subsequently clarified two points in the text.

| Choice | Effect on interpretation |
| --- | --- |
| Long spot and short perps | Each ordinary paired purchase matches units. Staking subsequently adds ETH without increasing the short. Falling ETH can therefore produce an unhedged loss even when the matched basis changes little. |
| Reserve and collateral | USDC is modeled at par except in specified shocks. Redemptions depend on liquidity that is not established by the posted rate. |
| Valuation | A single exchange close stands in for spot. A reconstructed mark stands in for the perp. There is no intrahour path. |
| Execution | Entry and rebalancing incur fees. Risk reductions can exceed normal clips. Depth nodes use historical interpolation or extrapolation. April depth and size assumptions persist throughout the added period. |
| Capital | NAV includes pending transfers at the applicable USDC mark. The 15% cap controls posted capital. Marked venue equity may exceed it. The 40% loss measure is a policy test on fresh states, without a guarantee of capital preservation. |
| Withdrawals and credits | Inclusion uses block intervals as proxies. Observed bridge times condition on matched deposits. Same-hour and delayed settlement are assumptions. Refunds do not reverse gas. |
| Stale data | A missing hourly spot or funding observation blocks ordinary choices. Daily capacity staleness has a separate flag and cannot block the policy. |
| Stress | Finite scenarios use actual cloned states. The 168-hour short cases include the event. The venue freezes after the first outage mark. Re-arming requires 168 fresh observations with pauses. No combined depeg-and-zero-floor scenario was run. |
| Returns | Annualization uses 8,760 hours and includes the initial label. Closing NAV marks open inventory without exit trades. Partial years and resampled paths do not predict future returns. |

## Exposure, stress and timing

Staking increases the ETH balance without an additional short. Paired trades change both legs by equal units, leaving this mismatch in place. If short exposure drops below the 40% lower band, the policy can buy toward its target. The separate loss test adds marked venue equity, absolute dollar mismatches and half the short notional. If that sum exceeds 40% of equity, the model cuts exposure again. Trading costs can then accumulate until the drawdown rule halts the portfolio.

Unhedged ETH exceeded 5% of equity at some point before the halt in 59 paths. In 2 paths it was below 5% just before the halt. Five percent is an illustration of the remaining room when margin is 15% and half the short notional is 20%. The actual test uses the observed balances and both asset mismatches. The halt itself requires an 8% drawdown.

All 59 halted paths matched the original state and cash-flow hashes. In 59 of them, ordinary purchases and mandatory risk reductions occurred in the same hour repeatedly, for 173 to 563 hours between each recorded peak and its halt. Across these intervals, including the halt, total trading fees, slippage and gas ranged from $187,606.20 to $297,829.06. The totals cover all trades in each interval. They do not measure costs attributable solely to repeated buying and trimming. See [the halted paths](validation/exposure_halts.csv).

F1–F3 and F8 multiply each affected spot price and its perp price by the same factor. They introduce no additional widening of the relative basis. The historical premium can still move. Execution uses dated median slippage estimates, carrying the April observation where later data are missing. Actual stressed spreads could be wider.

In F5 the model posts each dollar of perp gains, losses, funding and fees as one USDC unit. It translates those flows and USDC balances into dollars at the shocked price. It compares venue units at face value with dollar margin caps and maintenance thresholds. During a depeg these conventions can alter hedge offsets and which controls bind.

The resampled median of 7.95% exceeded historical growth of 7.41% by 54.21 basis points. The model pairs resampled funding and returns with open interest in its original chronological order. Joins between 168-hour blocks can introduce premium jumps. Both features can affect the distribution. This comparison does not isolate how much either contributed to the gap.

The [inherited route calculation](validation/timing_seconds.json) retains the interpolated sum of 40.698 seconds at p99. For a finite empirical bound use the [discrete calculation](validation/timing_seconds.json) of 42.041 seconds. Both depend on sampling and submission assumptions. Neither guarantees live timing.

## Selected verification results

The [control](validation/control.json) rebuilt the original manifest exactly with the same locked package versions on a different CPython distribution. Instrumented control and [instrumented refresh](checks/updated/summary.json) compare decision traces with the untouched engine. They include a synthetic overflow case. The refresh compared 1,681 pairs, with 0 different trajectory hashes. Maximum absolute balance reconciliation error was 9.313e-10 USD. On resampled paths the maximum fresh-state excess over the loss limit was 0.001000 USD, inside the one-cent reporting tolerance. The largest signed excess on stale rows was -1538.85 USD. A negative value indicates headroom. Maximum principal error was 4.129e-10 USD.

[Raw truncations](validation/prefix_tests.json) cut the history at 4,000, 12,000, 20,000, 28,383 labels. Each rebuild physically shortens the source series including registry-loaded yields. The panel, regimes, benchmark clocks, state and earnings must match the prefix of the longer run.

[Historical rule file](method/rules.json) preserves the legacy descriptions, including shorthand. The [sealed design](../DESIGN.md) records the implementation decisions and states the literal margin coefficient, mismatch formula, timing and test coverage. Only the reporting metadata in the copied [driver](method/run_all.py) changed. The [review record](../audit/README.md) distinguishes the reviewed version from the later wording changes.
