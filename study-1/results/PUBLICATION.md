# Study 1 · The Basis Trade Baseline

**Historical simulation · 23 June 2023 to 14 December 2026 UTC** · [Review record](../audit/README.md)

Round 1 failed. Round 2 passed on the revised submission. OpenBasis subsequently clarified two points in the text.

## What we tested

What did a dollar earn after paying for both sides of the trade, holding margin and keeping a reserve? The model buys ETH and BTC off venue and opens matching short perpetuals on Hyperliquid. Staking then adds ETH units without increasing the short. Uncommitted USDC earns the modeled Aave v3 rate on Arbitrum. We compare this portfolio with putting the whole dollar in Aave.

OpenBasis tested an earlier version of this policy before publishing Study 0. We knew its results on overlapping dates. This retrospective study repeats the fixed policy with refreshed inputs and a longer history. Study 0 described funding per dollar short. This study follows each dollar of total committed capital.

## What we expected

The earlier test suggested that the baseline could beat the reserve after costs, both in the full simulation and at the fifth percentile of the resampled paths. Neither test set a target percentage.

## What we found

The baseline earned 7.41% annualized after modeled costs, compared with 4.87% for leaving all capital in Aave USDC. Each starting dollar became **$1.2826** in the baseline and **$1.1799** in the reserve. The simulation starts with $2 million and covers 23 June 2023 through 14 December 2026 UTC.

![The baseline ended at $1.2826 per starting dollar and the reserve at $1.1799. The shaded region marks the added period.](figures/one-dollar.png)

*Figure 1 · Each hourly balance divided by $2 million. [Data and calculation](CLAIMS.md#trace-the-two-figures).*

During the 2,121 hours added after 17 September 2026 at 14:00 UTC, the baseline gained **0.476%** while the reserve gained **0.850%**. The baseline trailed by 37.45 basis points over this period. Both figures are cumulative.

During those hours the strategy earned $20,218.61 in net funding. As ETH fell from $2,460.06 to $1,374.55, the extra ETH earned through staking lost **$18,433.34** in value. It had no matching short. Changes in the price gap on the matched positions cost another $191.74. Together, those moves cost $18,625.09, allowing for rounding. After all income and costs, the strategy gained $12,142.03.

![The reserve pulled ahead during the added period and ended 0.850% higher, compared with a baseline gain of 0.476%.](figures/extension.png)

*Figure 2 · Cumulative growth measured from each balance at the September split. [Data and calculation](CLAIMS.md#trace-the-two-figures).*

The baseline completed the historical run without a halt. In 59 of 1,000 resampled histories the strategy hit the 8% drawdown rule. All 59 showed a costly pattern before the halt. As unmatched ETH accumulated, the strategy repeatedly bought toward its target and cut exposure again within the same hour to meet the risk limit. A separate venue-outage test lost 15.55% from its starting balance. A halt cannot cap losses at 8%.

## What it means for the design

The fixed policy cleared its two historical economic comparisons. The recent shortfall makes the full-period average a poor guide to the latest market. The strategy also trailed sUSDe on their shared dates. Neither comparison establishes a live advantage.

Both daily depth and open interest end on 3 April 2026. Every hour of the extension uses those last observations to estimate slippage and size limits. Spot and funding were refreshed independently. The simulation cannot establish the fills or size that would have been available in the later market.

The simulation also assumes that the reserve can supply cash when needed. In the added period, the $2 million portfolio requested 222 top-ups. Of these, 2 exceeded the latest reported pool liquidity snapshot. We cannot tell whether those withdrawals would have settled on time.

This is a historical simulation with open positions marked at the end. [Full study](REPORT.md) · [Study design](../DESIGN.md) · [Source checks](DATA_APPENDIX.md) · [Model assumptions](ASSUMPTIONS.md) · [Evidence for the results](CLAIMS.md) · [Verification](../verification/README.md) · [Review history](../audit/README.md)
