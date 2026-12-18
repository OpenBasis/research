# Study 1 · What a committed dollar earned

**Historical simulation · 23 June 2023 to 14 December 2026 UTC** · [Review record](../audit/README.md)

Round 1 failed. Round 2 passed on the revised submission. OpenBasis subsequently clarified two points in the text.

The baseline earned 7.41% annualized after modeled costs, compared with 4.87% for leaving all capital in Aave USDC. Each starting dollar became **$1.2826** in the baseline and **$1.1799** in the reserve. During the 2,121 hours added after 17 September 2026 at 14:00 UTC, the baseline gained **0.476%** while the reserve gained **0.850%**. The baseline trailed by 37.45 basis points over this period. Both figures are cumulative.

The design required the strategy to beat the reserve on two measures, full-period annualized growth and the fifth percentile of each portfolio’s resampled returns. They cannot establish whether an investor could have traded at the modeled prices. [Round 1](../audit/README.md) identified problems with price attribution, event records and reserve assumptions. This revision addresses the evidence while retaining the original trading decisions.

![The baseline ended at $1.2826 per starting dollar and the reserve at $1.1799. The shaded region marks the added period.](figures/one-dollar.png)

*Figure 1 · Each hourly balance divided by $2 million. [Data and calculation](CLAIMS.md#trace-the-two-figures).*

## From funding to total capital

OpenBasis tested an earlier version of this policy before publishing Study 0. We knew its results on overlapping dates. This retrospective study repeats the fixed policy with refreshed inputs and a longer history. Study 0 described funding per dollar short. This study follows each dollar of total committed capital. The [sealed design](../DESIGN.md) fixes the inherited rules and identifies differences between the old description and execution. All three original investment sizes are included.

We start in USDC. As the model buys ETH and BTC off venue, it shorts a matching quantity of perpetuals on Hyperliquid. The short target is 45% of total marked equity, split equally between ETH and BTC. Capacity, price moves and the margin rule change the achieved exposure. The remaining capital supports margin and reserve holdings. The model caps posted capital at 15% of equity and holds the reserve in Aave v3 USDC on Arbitrum. The model credits extra ETH units at the stETH rate and leaves them unhedged. BTC units earn no yield. The reserve comparator holds no hedge. The [hourly extract](../verification/equity.csv.gz) gives portfolio equity, reserve-only equity and portfolio funding for each hour.

| Measure | Baseline | All capital in reserve |
| --- | ---: | ---: |
| Initial balance | $2,000,000 | $2,000,000 |
| Ending marked equity | $2,565,275.09 | $2,359,861.73 |
| Cumulative gain | 28.26% | 17.99% |
| Geometric annualized return | 7.41% | 4.87% |
| Resampled fifth percentile | 6.72% | 4.52% |

Annualized baseline growth exceeded the reserve by 254.38 basis points. The end balances differ by $205,413.36. In the base run the largest peak-to-trough drawdown was 0.594%. The base path recorded 0 halts, 0 liquidations, 812 trims and 4,141 top-ups.

At the final mark the model held $572,545.02 in ETH exposure and $536,170.19 in BTC, with $372,131.50 in venue equity, $1,084,428.38 in the reserve and $0.00 in transit. The open shorts had notionals of $548,006.98 and $535,865.92 respectively. Short notionals measure exposure and do not increase marked assets. No terminal unwind costs are charged.

## The new months earned less than the reserve

![The reserve pulled ahead during the added period and ended 0.850% higher, compared with a baseline gain of 0.476%.](figures/extension.png)

*Figure 2 · Cumulative growth measured from each balance at the September split. [Data and calculation](CLAIMS.md#trace-the-two-figures).*

At the 17 September 2026 14:00 UTC split, the refreshed strategy held $2,553,133.06 and the reserve account held $2,339,970.78. The books kept their positions. Subsequent gains were $12,142.03 and $19,890.94. Each percentage uses its own starting balance.

| Dollar contribution | Full study | Extension alone |
| --- | ---: | ---: |
| Net funding | $390,504.26 | $20,218.61 |
| Reserve interest | $182,959.39 | $8,677.13 |
| stETH accrual | $45,740.54 | $3,713.45 |
| Spot and perp price changes combined | −$22,721.44 | −$18,625.09 |
| Perp fees | −$7,104.16 | −$418.59 |
| Spot costs | −$15,782.53 | −$930.53 |
| Slippage | −$478.97 | −$14.45 |
| Route gas | −$7,842.00 | −$478.50 |
| Venue loss and USDC revaluation | $0.00 | $0.00 |
| **Net gain** | $565,275.09 | $12,142.03 |

The spot price leg lost $598,714.10 in the added hours and the short price leg gained $580,089.01. Their combined change absorbed 92.1% of net funding. Over the full study, the portfolio received $412,505.15 in funding and paid $22,000.89. The [hourly extract](../verification/equity.csv.gz) shows net funding payments in 3,521 hours. The equally weighted average of the ETH and BTC funding rates was negative in 3,655 hours. The two counts differ because the dollar value of each short can move away from half the total. Amounts above are arithmetic contributions with rounding. See [dollar decomposition](tables/decomposition_2m.json) and [window reconciliation](validation/windows.json).

### Which price moves mattered

| Price contribution | Unhedged ETH | Matched basis | Combined | Unhedged share of loss |
| --- | ---: | ---: | ---: | ---: |
| Full history | −$21,467.05 | −$1,254.38 | −$22,721.44 | 94.48% |
| Refreshed overlap | −$3,033.71 | −$1,062.64 | −$4,096.35 | 74.06% |
| Added hours | −$18,433.34 | −$191.74 | −$18,625.09 | 98.97% |

The staking income entry values new ETH units at the previous spot price. We then multiply the unmatched ETH units, including that hour’s accrual, by the change in ETH spot. For the matched units of each asset, we multiply the previous short quantity by the change in spot less the change in the perp price. BTC units matched throughout. The components reconcile to the recorded price entries for all 30,503 transitions. The largest hourly difference was 3.38e-10 dollars. Independent rounding can leave a one-cent difference.

Unhedged ETH rose from 15.8506 units at the split to 17.6592 at the end. ETH spot fell from $2,460.06 to $1,374.55. That accounts for 98.97% of the combined extension price loss. At 2025-10-07T13:00:00Z the extra units reached their highest dollar value of $47,138.93. Valuing the two legs at their respective marks instead gives an ETH dollar mismatch of $46,962.09 at that time. The risk test uses the latter measure and the BTC mismatch.

The base path recorded 812 hours of paired risk reductions, including 45 in the added segment. The total short notional reduced was $3,299,014.43. Unhedged ETH ranged from 0.22% to 1.89% of end-of-hour equity on those dates. The count of base hours with both an ordinary purchase and a paired risk reduction was 0. [Attribution and risk checks](validation/exposure.json) · [Calculation](../code/checks/exposure.py).

### Could the reserve support the model?

The passive comparison used the generic APY. Substituting only the base field in the same rate calculation gives 4.7948% against 4.8662% with the generic field. The difference is 7.14 basis points annualized, or $5,586.42 in ending value. The native series includes 77 snapshots with a reward, applied for 1,848 hours. This comparison holds the clock and compounding fixed. It cannot establish how much reward a participant could collect.

The first native USDC observation used on 2023-06-29T00:00:00Z reported $17,196 in tvlUsd. The minimum, $4,751, first applied on 2023-06-30T00:00:00Z. We use the recorded tvlUsd, the source’s dollar measure of pool liquidity, as a comparison point for the size of a withdrawal. The counts below use 30,360 active native hours. Each hour uses the latest strictly earlier observation. A single observation can supply many hours.

| Strictly prior native tvlUsd | Hours below | Share of native hours |
| --- | ---: | ---: |
| $100,000 | 171 | 0.56% |
| $2,000,000 | 3,051 | 10.05% |
| $5,000,000 | 4,666 | 15.37% |

| Observed UTC | First modeled UTC | tvlUsd | Posted APY | Hours | Top-ups | Above snapshot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-11-16 23:01:13.001Z | 2026-11-17 00:00:00Z | $22,797 | 12.86% | 24 | 2 | 0 |
| 2026-11-20 20:01:04.455Z | 2026-11-20 21:00:00Z | $26,423 | 12.94% | 27 | 4 | 2 |

The table lists every extension snapshot below $100,000. The $2 million portfolio made 6 margin requests in those 51 modeled hours. Across the entire extension, 2 of its 222 top-up requests exceeded the latest available snapshot. We compare one request at a time with the prior recorded amount. Actual balances could change between observations, and a deposit of this size could itself change the rate and available cash. These snapshots cannot establish utilization, actual settlement or the price of an immediate withdrawal.

[D6 rate and liquidity checks](validation/source_clock.json) · [Calculation](../code/checks/sources.py)

From 16 through 21 November 2026 UTC, the passive account earned $2,609.35 in 144 hours, or 13.1% of its extension gain. This retrospective window checks a question raised in Round 1. It is part of the continuous account history.

### Annualized results by calendar period

| Year | Hours | Baseline APY | Reserve APY | Gap, bp |
| --- | ---: | ---: | ---: | ---: |
| 2023 (partial) | 4,608 | 5.67% | 5.12% | +54.8 |
| 2024 | 8,784 | 13.82% | 7.69% | +612.8 |
| 2025 | 8,760 | 6.32% | 3.94% | +238.5 |
| 2026 (partial) | 8,352 | 3.07% | 2.79% | +27.5 |

The 2023 period begins on 23 June. The 2026 period ends on 14 December. The partial-year figures are annualized, so they differ from the actual gain over each period. The 2026 figure includes the weaker extension.

### How the same policy behaved in different markets

| Regime | Hours | Annualized conditional growth |
| --- | ---: | ---: |
| Crash | 3,751 | 0.60% |
| Rally | 5,496 | 17.45% |
| Range, nonnegative funding | 20,037 | 6.32% |
| Range, negative funding | 1,220 | 3.82% |

The trailing 720-hour basket return below −15% defines a crash and above +15% defines a rally. For the other hours the sign of mean funding across the two assets over at most 168 observations divides the range. These annualized figures compound disjoint sets of hours. The portfolio never switches strategy by regime.

## Reproducing V1 and isolating revisions

The [control run](validation/control.json) in the new environment reproduced 99 of 99 archived artifacts byte for byte. Original annualized growth was 7.82731% through the split. Rerunning that same interval with the new vintage gave 7.82731%. The change in ending strategy equity was $0.13. The full-period change is driven by the added calendar, with a much smaller contribution from revised inputs.

The first equity difference occurs at 2025-10-25T17:00:00Z. The refreshed feed supplies 10 previously absent USD closes per asset. The final overlap label also uses revised stETH and Aave observations because a September intraday record is missing from each new series. Restoring the original panel entries reproduces all V1 balances, counters, postings and terminal states. The [input comparison](validation/vintage_fields.json), [window comparison](validation/windows.json) and [truncation tests](validation/prefix_tests.json) expose the differences and timing checks.

## Capital and execution

| Capital | APY | Mean share of target | Annual slippage, bp | Worst drawdown | Modeled costs |
| --- | ---: | ---: | ---: | ---: | ---: |
| $500,000.00 | 7.66% | 87.99% | 0.63 | -0.68% | $13,427.56 |
| $2,000,000.00 | 7.41% | 83.67% | 0.59 | -0.59% | $31,207.66 |
| $5,000,000.00 | 7.01% | 79.25% | 0.53 | -0.51% | $65,222.49 |

The model paid 4.5 basis points on perp execution, 10 basis points on spot, dated slippage and $1.50 per route operation. The mean deployment ratio compares short notional to the 45% target using V1's capped reporting ratio. Slippage is annualized against mean marked equity. The following counts are measured at the decision branches, separately from the older approximation in [base runs](tables/capacity_base_runs.csv).

| Capital and asset | OI limits | Execution clips | Funding limits | Cash limits | Multiple limits | Ties |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| $0.5m · ETH | 4,106 | 0 | 105 | 0 | 105 | 0 |
| $0.5m · BTC | 4,331 | 0 | 164 | 0 | 136 | 0 |
| $0.5m · either | 4,332 | 0 | 196 | 0 | 168 | 0 |
| $2m · ETH | 5,669 | 5 | 162 | 0 | 155 | 0 |
| $2m · BTC | 6,133 | 2 | 230 | 0 | 203 | 0 |
| $2m · either | 6,140 | 5 | 286 | 0 | 255 | 0 |
| $5m · ETH | 7,196 | 58 | 184 | 0 | 196 | 0 |
| $5m · BTC | 7,282 | 49 | 240 | 0 | 248 | 0 |
| $5m · either | 7,372 | 70 | 306 | 0 | 326 | 0 |

Counts can overlap. “either” is the union across assets, and the per-asset rows expose simultaneous limits. The open-interest test compares desired exposure with the 1% cap before later limits. Ordinary clips are capped at $100,000 per asset per hour. Funding room and cash can restrict increases. A later risk trim can still reduce the position. [Constraint tests](../code/checks/supplementary.py) · [Constraint counts](checks/updated/capacity_summary.csv).

At $2 million the instrumented code shows 6,140 hours in which at least one asset's planned exposure exceeded its open-interest limit. V1's aggregate approximation counts 6,194 hours. Those quantities use different definitions. Deployment and annualized growth fall across the tested sizes. Under the carried values, open interest constrained ETH in 0 added hours and BTC in 0. At $5,000,000, the ordinary execution clip constrained ETH in 9 added hours and BTC in 9. See [limits in the extension](validation/extension_limits.json). There is no measured live capacity breakpoint. Both daily depth and open interest end on 3 April 2026. Every hour of the extension uses those last observations to estimate slippage and size limits. Spot and funding were refreshed independently. The simulation cannot establish the fills or size that would have been available in the later market.

## Resampling and alternative returns

| Series | Median | 5th percentile | 1st percentile |
| --- | ---: | ---: | ---: |
| Baseline | 7.95% | 6.72% | 5.90% |
| Reserve | 4.87% | 4.52% | 4.38% |

The baseline's fifth percentile exceeded the reserve's fifth percentile by 219.83 bp. The fifth percentile of the paired differences was 200.01 bp. Subtracting separate quantiles and taking a quantile of pairwise differences answer different questions.

In 1,000 of 1,000 paired paths the baseline finished ahead. 59 paths triggered a halt and 0 had a liquidation. This sample frequency cannot forecast the chance of beating the reserve. [Paired returns](tables/bootstrap_paths.csv) · [Path checks](checks/updated/f7_paths.csv).

The resampled median of 7.95% exceeded historical growth of 7.41% by 54.21 basis points. The model pairs resampled funding and returns with open interest in its original chronological order. Joins between 168-hour blocks can introduce premium jumps. Both features can affect the distribution. This comparison does not isolate how much either contributed to the gap.

### Repeated trading before the simulated halts

Staking increases the ETH balance without an additional short. Paired trades change both legs by equal units, leaving this mismatch in place. If short exposure drops below the 40% lower band, the policy can buy toward its target. The separate loss test adds marked venue equity, absolute dollar mismatches and half the short notional. If that sum exceeds 40% of equity, the model cuts exposure again. Trading costs can then accumulate until the drawdown rule halts the portfolio.

Unhedged ETH exceeded 5% of equity at some point before the halt in 59 paths. In 2 paths it was below 5% just before the halt. Five percent is an illustration of the remaining room when margin is 15% and half the short notional is 20%. The actual test uses the observed balances and both asset mismatches. The halt itself requires an 8% drawdown.

All 59 halted paths matched the original state and cash-flow hashes. In 59 of them, ordinary purchases and mandatory risk reductions occurred in the same hour repeatedly, for 173 to 563 hours between each recorded peak and its halt. Across these intervals, including the halt, total trading fees, slippage and gas ranged from $187,606.20 to $297,829.06. The totals cover all trades in each interval. They do not measure costs attributable solely to repeated buying and trimming.

In 21 halted paths, at least one same-hour purchase and trim occurred at an end-of-hour unhedged share below 5% during the drawdown interval. Conversely, 47 paths had at least one hour above 5% without a paired trim. The 5% observation alone cannot identify a trigger. The actual decision drawdowns ranged from 8.0000% to 8.1340%. The close after exiting can show a different loss. Among the ten lowest-return paths, 10 halted. Among the fifty lowest, 35 halted. Isolating the effect of this sequence would require a separate test. [Path evidence](validation/exposure_halts.csv) · [Trace method](../code/checks/exposure.py).

### Matched comparisons

| Comparison | First UTC date | Hours | Baseline APY | Comparator APY | Gap, bp |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3-month Treasury proxy | 2023-06-23 | 30,504 | 7.41% | 4.62% | +279.3 |
| stETH yield | 2023-06-23 | 30,504 | 7.41% | 2.95% | +446.0 |
| Aave USDC | 2023-06-23 | 30,504 | 7.41% | 4.87% | +254.4 |
| sUSDe | 2024-02-17 | 24,768 | 7.66% | 8.89% | -123.3 |
| sDAI | 2023-06-23 | 30,504 | 7.41% | 4.27% | +313.8 |
| Half stETH yield, half zero | 2023-06-23 | 30,504 | 7.41% | 1.46% | +594.6 |

The model trails sUSDe over their shared history. The comparators cover different risks, maturities and access constraints. All rows end at 23:00 UTC on 14 December 2026. A positive gap favors the baseline. The Treasury proxy rolls a modeled 91-day discount return. The stETH rows describe unit growth and exclude changes in ETH price. [Exact windows](validation/source_clock.json).

### Sensitivities

| Single change | APY | Worst drawdown | Liquidations |
| --- | ---: | ---: | ---: |
| Original 45% target | 7.41% | -0.59% | 0 |
| 30% target | 6.71% | -0.36% | 0 |
| 40% target | 7.20% | -0.52% | 0 |
| Zero reserve yield | 4.90% | -0.66% | 0 |
| Doubled costs · F6 | 6.98% | -0.63% | 0 |

Only the listed input changes were run. Removing reserve yield leaves the ETH accrual intact. The double-cost test is F6 and is counted once.

## What failed under stress

| Family | Cases | Worst trough | Liquidations | Halt events | Re-arms | Trims |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F1 · Price gaps | 240 | -0.31% | 0 | 0 | 0 | 1,567 |
| F2 · Day-long ramps | 80 | -0.10% | 0 | 0 | 0 | 1,260 |
| F3 · Historical shock replays | 120 | -0.43% | 0 | 0 | 0 | 750 |
| F4 · Venue outages and loss | 100 | -15.55% | 0 | 100 | 100 | 23 |
| F5 · USDC or yield shocks | 60 | -3.48% | 0 | 0 | 0 | 841 |
| F8 · Transfer disruptions | 72 | -0.03% | 0 | 0 | 0 | 569 |

The 672 rows above are conditional scenarios. Trough change is measured from the immediately preceding account state. The largest loss came from a 30-day venue outage with zero recovery. It reached 15.55% below the anchor. All outage cases halted. The re-arm counter can resume after the specified fresh observations. A modeled re-arm during a permanent outage does not restore a failed venue.

All reported scenario horizons fit. The 10 selected states include the median, three lows and historical extremes. There were 0 shifts. All F1–F3 cases avoided liquidation. The smallest F4 gap between loss and the actual anchor bound was 20.39 percentage points. The largest F5 amplification above proportional exposure was 0.632 percentage points against a one-point limit. A combined depeg and yield shutdown remains untested. F6 and F7 are full-window analyses reported separately. See [stress rows](tables/stress_battery.csv) and [family checks](validation/family_checks.json).

F1–F3 and F8 multiply each affected spot price and its perp price by the same factor. They introduce no additional widening of the relative basis. The historical premium can still move. Execution uses dated median slippage estimates, carrying the April observation where later data are missing. Actual stressed spreads could be wider.

The 120 downward F1 cases include 84 that shock ETH. In these ETH cases the unhedged price contribution ranged from −$6,334.80 to −$239.26 in the event hour. The other downward F1 cases shock BTC alone and retain underlying ETH moves. In 60 of 60 downward F3 replays, the unmatched ETH contribution was negative over the event, ranging from −$10,251.55 to −$549.16. These are components of the recorded scenarios, including underlying price changes. Over each full test, the loss limit triggered a trim in 70 of the F1 cases and 34 of the F3 cases. [Every downward case](validation/exposure_down.csv).

In F5 the model posts each dollar of perp gains, losses, funding and fees as one USDC unit. It translates those flows and USDC balances into dollars at the shocked price. It compares venue units at face value with dollar margin caps and maintenance thresholds. During a depeg these conventions can alter hedge offsets and which controls bind.

### How quickly margin could arrive

| Seconds | p50 | p95 | p99 |
| --- | ---: | ---: | ---: |
| Redemption, assumed submission plus gap | 5.000 | 6.000 | 6.000 |
| USDC transfer, assumed submission plus gap | 5.000 | 6.000 | 6.000 |
| Matched bridge credit | 8.404 | 19.998 | 26.964 |
| Modeled sum under independence | 18.964 | 30.957 | 37.815 |
| V1 interpolated quantile sum | 24.572 | 38.568 | 40.698 |
| Discrete empirical upper bound | 24.610 | 38.594 | 42.041 |

Only the credit interval has a matched on-chain start and a ledger endpoint. The submission allowance is five seconds for each of the first two legs. The model uses individual block intervals as proxies for their inclusion times. The independent sum convolves these empirical distributions.

V1 uses linear interpolation even in the dependence calculation. For a finite empirical distribution that can put the claimed upper bound below its required order statistic. The additional check uses the first observation reaching each required cumulative probability. At p99 the discrete sum is 42.041 seconds against V1's 40.698. Both are conditional on the proxies and the observed sample. Neither can guarantee a live waiting time. The same-hour and two-hour modeling rules are unchanged.

The normal $2 million path recorded 4,141 requests. With a fixed two-hour delay, the separate route check recorded 4,790 requests, 2,182 capped landings and 0 overflows. Across failure scenarios, 30 actual attempts failed. Failed transfers refund at the attempted landing and still consume gas. Across those distinct stress runs the refunds totaled $4,211,894.98. The model recorded 29 same-hour resubmissions. Reserve funds are fungible, so actual reuse is uncertain. Separately, 111 attempted queue entries overflowed in the eight-hour stress runs and refunded $803,157.45 immediately. These sums aggregate independent cases and are not losses on one portfolio. [Per-run reconciliation](checks/updated/transfer_runs.csv) · [Timing estimates](validation/timing_seconds.json).

### What the event tests cover

The saved Hyperliquid feeds contain 10 incident records and 50 scheduled maintenance notices. The sealed design retained 3 inherited dates for the overlap and added one Arbitrum degradation and 13 scheduled upgrades for the extension. The other 9 incident records, including 2 marked major, and 37 earlier scheduled notices fall outside that selection. The tests cover the registered dates only.

The official API delay update records **29 July 2025, 14:10–14:47 UTC**. The update text states the interval. Its display time matches the start, while the separate started_at field differs. The inherited anchor is **30 July 2025, 12:00 UTC**, 22 hours later than the floored incident hour. The inherited case is a conditional stress test. It does not simulate the documented time of the incident. The 15 August 2024 network upgrade ended near the missing 13:00 UTC funding label. The timing alone cannot establish cause.

The [notice table](validation/notice_reconciliation.csv) covers only the 60 Hyperliquid records. The [event register](../inputs/registry/census.json) tracks Arbitrum separately using the archived third-quarter and fourth-quarter records. It separates Arbiscan explorer alerts from the [18 November Arbitrum One degradation](https://status.arbitrum.io/cmwmb4jwp01yx13ntullyvg70) included in the stress tests.

[Registered dates and first shock hours](validation/event_selection.csv) · [Incident and maintenance coverage](validation/source_clock.json)

Of the 17 registered dates, 16 qualified for both delay scenarios. The 12 December notice left 63 hours after its anchor. Scheduled or degraded service does not establish an individual credit failure. The shock starts in the next modeled hour.

## Conclusion and review status

The policy cleared the two predeclared economic comparisons for these inputs. The added period underperformed the reserve, and the outage stress exceeded the drawdown trigger. The known data gaps and unchanged assumptions limit claims about trading today. No protocol comparison or live performance claim follows.

OpenBasis used separate preparation and review roles within one process. [Round 1](../audit/README.md) ended in FAIL. Round 2 closed all seven earlier findings and passed all nine criteria on revision `66b4549`. The verdict covers that revision. The reviewer recorded two new minor findings. OpenBasis then clarified the funding counts, the portfolio size used for the reserve comparison and the scope of the notice records. These later changes were checked internally.

The [verification guide](../verification/README.md) explains how to check selected calculations on the published outputs. A full rebuild requires the original inputs and records described in the [data guide](../DATA.md). The [source appendix](DATA_APPENDIX.md), [assumption register](ASSUMPTIONS.md), [claim index](CLAIMS.md) and [run instructions](../README.md) give the evidence for review.
