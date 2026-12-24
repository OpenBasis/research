# Study 2 · The Staking Hedge

**Historical simulation · 23 June 2023 to 14 December 2026 UTC** · [Review record](../audit/README.md)

When a portfolio buys one ETH and shorts one ETH, it starts with equal quantities. Staking adds ETH to the long side. Study 1 left those rewards exposed to changes in the ETH price. We tested a rule that checked the gap daily and could increase the short when trading limits allowed.

In our $2 million historical simulation, the value of ETH left unmatched by the short averaged **0.753853% of portfolio equity** under the baseline and **0.003904%** under the daily rule. That was a **99.48%** reduction. After modeled costs, annualized growth rose from **7.4100% to 7.6945%**, a gain of 28.45 basis points. The hedged portfolio finished **$23,734.60** ahead in marked equity.

The gain depended heavily on when ETH fell. The final 2,121 hours accounted for **76.11%** of the ending advantage. We already knew about the losses on unhedged rewards in that period when we designed the test. The hedge trailed in 2024 and on **313 of 1,000** resampled paths. Its worst simulated venue outage loss was slightly larger.

## What changed for each dollar

The baseline holds ETH and BTC off venue and shorts matching quantities of perpetual futures on Hyperliquid. It targets short positions worth 45% of total equity, initially split equally between the assets. The remaining capital supports margin and a USDC reserve in Aave v3 on Arbitrum. We model staking as growth in ETH units at the stETH rate. BTC earns no staking income.

The [sealed design](../DESIGN.md) names the refreshed Study 1 baseline A and the daily hedge B. The primary test compares B with A on the same prices, funding rates and capital. One starting dollar grew to **$1.2945** with the hedge and **$1.2826** in the baseline. Leaving it entirely in the reserve produced **$1.1799**.

| Full history | Baseline A | Hedge B |
| --- | ---: | ---: |
| Marked ending equity | $2,565,275.09 | $2,589,009.69 |
| Cumulative net gain | 28.2638% | 29.4505% |
| Annualized net growth | 7.4100% | 7.6945% |
| Average unmatched ETH as a share of equity | 0.753853% | 0.003904% |
| Peak unmatched ETH as a share of equity | 1.9054% | 0.1123% |
| Maximum drawdown from hourly closing peaks | 0.5937% | 0.1277% |
| Trading costs and gas | $31,207.66 | $31,245.00 |

Each hour we take the absolute difference between ETH held and ETH short, value it at spot and divide by portfolio equity. The 99.48% reduction compares the averages of those hourly fractions. In dollar terms, the mean gap fell from $18,464.95 to $83.18. This measure leaves out differences between spot and futures prices, venue failure and other risks.

Both portfolios held shorts at all 30,504 closes. Each paid entry costs at the first mark and accrued returns over 30,503 intervals. We annualize the ratio of ending to starting equity by raising it to the power 8,760 divided by 30,504 and subtracting one. The reserve comparator earns one additional initial credit. Both portfolios still held open positions at the final mark. The simulation excludes the costs of closing them.

## How much of the trade stayed in place

A portfolio could shrink its ETH gap by trading less. To qualify, B had to retain at least 95% of A’s average short exposure and at least 95% of its ordinary matched positions, measured separately as shares of equity. The second test excludes staking rewards and the short against them. B retained 100.67% and 98.73% respectively.

The design also required at least a 90% cut in the average gap across all hours and across each portfolio’s active hours. Even a small shortfall in unrounded annualized growth would fail the test. B had to beat the passive reserve over the full history and at the fifth percentile of resampled growth. Historical drawdown and the number of resampled paths with a halt could not increase. The liquidation and stress limits also applied. B met [all ten conditions](decision.json).

Each day the model uses the 00:00 UTC observation to check whether it can hedge more ETH. It takes the smaller of the unhedged rewards still held and the excess of ETH held over the total short. It can try once at the first eligible hour later that day. Ordinary trades and mandatory risk reductions take priority. It rechecks inventory and uses only collateral already posted. The hedge shares the ordinary trade’s size and open interest limits and must pass the loss test after costs.

Of 1,270 positive signals, 974 led to fills that added a total of 17.0106 ETH to the short. The model canceled 124 signals before an attempt and 172 attempts produced no fill. At the end, A held 17.6592 ETH above its short and B held 0.0231 ETH above its short. Both finished with no pending transfers or orders. [Historical balances and execution counts](historical.json).

## Where the additional $23,735 came from

![The hedge’s advantage grew most in the last 2,121 hours.](../figures/hedge-advantage.png)

*Figure 1 · The difference in marked equity between the daily hedge and the baseline. Both start with $2 million.*

Price movements on unmatched rewards cost A $21,467.05. The same component contributed $454.79 to B. That change explains most of the difference. The hedged portfolio earned less in new staking rewards. It also had different funding income, reserve balances and trading costs.

| Contribution to the difference in ending equity | Hedge minus baseline |
| --- | ---: |
| Price changes on unmatched staking rewards | +$21,921.84 |
| Spot and perpetual price changes on matched units | −$211.05 |
| Funding | +$2,026.90 |
| Reserve interest | +$1,725.79 |
| Newly earned ETH valued at the prior spot price | −$1,691.53 |
| Additional trading costs and gas | −$37.34 |
| **Total** | **+$23,734.60** |

Amounts are rounded separately. The price contribution from unmatched principal was less than one cent. The new hedge orders cost $20.86 in fees and slippage. Including changes to ordinary trading and transfers, B spent $37.34 more than A on trading costs and gas.

At 14:00 UTC on 17 September 2026, B led by $5,669.33. We carried both portfolios forward without resetting any positions. Over the next 2,121 hours A gained 0.4756% and B gained 1.1805%, each measured from its own opening balance. The price loss on uncovered rewards fell from $18,433.34 to $19.79. B’s lead widened by $18,065.27.

That period motivated the experiment. It provides a particularly clear example of how the hedge works. It also makes the result sensitive to one known stretch of history. Hedging the rewards also gives up some of the upside when ETH rises. In 2024, B earned 13.7561% annualized against A’s 13.8172%. In the hours classified as rallies, B earned 15.2911% annualized against 17.4488% for A. In hours outside the rally and crash groups with negative average funding, B also trailed, at 1.8562% against 3.8246%. These [period returns](periods.csv) group hours by market conditions.

## When the hedge fell behind

We assembled 1,000 alternative histories from the same observations. Each used 182 randomly selected one-week blocks, joined and trimmed to 30,504 hours. All four trading policies and the reserve saw the same draws. Open interest and the original daily data warning stayed in calendar order.

![The hedge trailed in 313 of 1,000 paired resamples.](../figures/paired-resamples.png)

*Figure 2 · Annualized growth with the hedge minus baseline growth on each matched path. One basis point is 0.01 percentage point.*

The hedge led on 687 paths and trailed on 313. Its median advantage was 14.00 basis points. Its worst shortfall was 96.77 basis points. The baseline halted on 59 paths and the hedge on none.

| Annualized growth | 5th percentile | Median | 95th percentile |
| --- | ---: | ---: | ---: |
| Baseline A | 6.7220% | 7.9521% | 9.1655% |
| Hedge B | 7.1794% | 8.1095% | 9.0402% |
| Reserve | 4.5238% | 4.8663% | 5.2101% |

Two ways of measuring the lower tail give different answers. Rank each portfolio separately and B’s fifth percentile exceeds A’s by **45.74 basis points**. The portfolios can reach those ranks on different paths. Subtract A from B on every matched path first, then rank the differences, and the fifth percentile is **−40.23 basis points**. The first comparison describes weak outcomes for each portfolio. The second measures how far the hedge can trail under the same conditions.

Block joins accounted for 0.59% of hours and 4.35% of the absolute combined price contribution in B. The joins can introduce abrupt changes. These [resampled outcomes](paths.json) describe variation within reused data. The counts cannot tell us the probability of beating the baseline in the future.

## A separate test of buying and cutting back

In some simulated hours the baseline bought spot and added an equal short, then had to reduce paired positions to satisfy its loss limit. We tested a screen that reduces or rejects a purchase if the proposed trade would exceed that limit. Policy C adds the screen to A. Policy D adds it to B. All four retain the mandatory reductions.

The historical baseline had no such reversal hours. The screen left historical growth unchanged with or without the hedge. On the resampled paths, A recorded 32,721 reversal hours across 386 paths. B, C and D recorded none. C halted on no path, earned more than A on 381, tied on 614 and earned less on five. C’s costs rose on seven paths.

D matched B’s growth on all 1,000 paths. With the purchase screen in place, the hedge (D) led the screened baseline (C) on 625 paths and trailed on 375. The median difference in annualized growth (D minus C) was +9.87 basis points. A few large shortfalls pulled the mean down to −1.28 basis points. This secondary comparison holds the screen fixed. We cannot attribute the changes in costs or halts to a single order.

## What happened in simulated venue outages

The worst loss in the common outage scenarios reached **15.5667%** for B and **15.5525%** for A, measured from each portfolio’s last mark before the shock. Several outages starting at the same mark reached these troughs, including a 30-day outage with zero recovery. The 8% drawdown rule can halt trading after a sudden loss. It cannot cap that loss at 8%.

Each policy faced 672 common stress scenarios, starting from its own holdings at times chosen using the baseline. The three variants each faced a further 672 scenarios using their own selection of starting points. All 100 common outage scenarios per policy triggered a halt and subsequent rearming of the trading rule. No liquidation occurred in any of the 8,736 cases. All binding [stress limits](stress.json) held.

Worst losses at the ends of the common outage scenarios reached 15.3228% for B and 15.2978% for A. When USDC fell below par, we measured losses beyond the direct effect on the starting USDC balance. That additional loss peaked at 0.6355 percentage points of starting equity for B and 0.6315 for A, below the one-point limit.

A delay in moving reserve funds can change which trades the portfolio makes. Under a hypothetical 15% market rise, extending the transfer time from two hours to eight changed B’s seven-day return by between −1.90 and +0.09 basis points across ten common starting points. At 16 separate event dates the range was −2.19 to +0.19 basis points. These [transfer comparisons](transfer_comparisons.json) impose the same shock at each date. A scheduled event does not establish that a transfer failed or prices jumped.

## Scale, costs and the reserve

The hedge finished ahead of the baseline in all seven [sensitivity tests](sensitivity.json). Annualized returns declined as starting capital increased. Removing reserve interest lowered B’s growth from 7.6945% to 5.1768%.

| Separate historical test | Baseline A | Hedge B |
| --- | ---: | ---: |
| $500,000 initial capital | 7.6644% | 7.9617% |
| $5 million initial capital | 7.0105% | 7.3179% |
| Two-hour margin transfer | 7.4052% | 7.7068% |
| 30% short target | 6.7083% | 6.8942% |
| 40% short target | 7.2004% | 7.4320% |
| Zero reserve yield | 4.9039% | 5.1768% |
| Double execution costs and gas | 6.9834% | 7.2450% |

Each row changes one assumption. The screen left growth unchanged in all seven. The full-period passive reserve earned 4.8662% annualized. The Treasury proxy earned 4.6173%, stETH 2.9502%, sDAI 4.2719% and the equal mix of stETH and a zero-yield asset 1.4644%. These [comparisons](comparators.csv) use rates and exclude token price changes.

The sUSDe series starts on 17 February 2024. Over its shorter 24,768-hour overlap it earned 8.8880% annualized, ahead of B at 8.0063% and A at 7.6551%. The rate series do not put all instruments on an equal footing for risk, redemption or execution.

## What the simulation leaves open

Daily market depth and open interest end on **3 April 2026**. The model carries those observations through all 2,121 hours of the final period. The previous day’s depth was unavailable for 6,504 hours and open interest for 6,096. The baseline’s separate warning for older observations covered 6,095 hours, including 246 of B’s 974 hedge fills. Modeled capacity in the period that contributed most of the gain remains uncertain.

Three hours lacked funding observations for both assets. The model assigned zero funding and suspended voluntary trading for those hours. It estimated perpetual prices using spot and the recorded premium. Against 4,987 overlapping venue closes, the root mean square errors were 9.98 basis points for ETH and 10.39 for BTC. The price stresses moved spot and perpetual marks together without adding a separate widening of their spread.

The model assumes that reserve funds normally reach the venue within the hour. Two of B’s 270 requests in the final period exceeded the preceding pool snapshot. A snapshot cannot establish immediately available cash. The daily hedge requires whole lots of 0.0001 ETH and at least $10 per fill. The inherited trading rules allowed 3,303 ordinary executions below $10 in each of A and B. No live orders tested those assumptions.

## What readers can verify

The revised submission passed all nine criteria in [one formal review round](../audit/README.md). We examined all five minor findings, recorded a response to each and retained the calculations. Floating-point rounding changed hedge timing on three of the 1,000 resampled paths. The historical path showed no such change. The effect on returns in those three paths remains unknown.

Rerunning the submitted code on the same machine with the same software and prepared Study 1 inputs reproduced all 8,769 outputs byte for byte. Readers can [check selected calculations](../verification/README.md) from the published results. A full replay requires [raw market data and prepared inputs](../DATA.md) and [intermediate records](../PUBLICATION-NOTES.md) that remain private.

The daily hedge kept the ETH position close to matched while preserving participation and improving net growth over this history. The evidence is strongest for the reduction in unmatched ETH. The size and direction of the return difference remain sensitive to the path of prices.
