# Sources and coverage

**Historical simulation · 23 June 2023 to 14 December 2026 UTC** · [Review record](../audit/README.md)

Round 1 failed. Round 2 passed on the revised submission. OpenBasis subsequently clarified two points in the text.

All dates use UTC. See the [request registry](../inputs/registry/sources.json), [data guide](../DATA.md), [overlap and missing dates](../inputs/checks/capture.json) and [timing checks](validation/source_clock.json). The 4 main December 15 collection logs contain 496 responses and 3 Treasury timeouts. The archive separately records 12 earlier unsuccessful attempts and the 18 November incident receipt. These are additional to the 499 main requests. Raw source bytes include records beyond the cutoff where a vendor supplies its current history. Only cropped or correctly lagged records enter calculations. The [publication notes](../PUBLICATION-NOTES.md) explain which archived records are withheld.

### Hourly settlement and price data

D1 supplies 30,501 ETH and 30,501 BTC funding records for 30,504 labels. Funding is absent on 2 July 2023 at 20:00, 23 August 2023 at 20:00 and 15 August 2024 at 13:00 for both. The modeled cash flow is zero on missing hours and the premium carries. The first stale observation blocks ordinary choices. No funding gap lasts two consecutive hours. Settlement times lag the floored hour by up to 887.645 seconds. 4 records per asset lag by more than a minute. Subhour execution remains unknown. Study 0 uses the compensated interval, one hour earlier than the V1 settlement label.

D2 supplies the preceding Coinbase USD close for every in-study label. The historical control lacked 25 October 2025 at 17:00–21:00 and 8 May 2026 at 03:00–07:00. The revised ETH volume left the close unchanged. From May 12, 2023, each asset has 441 pre-entry funding records and 1,007 pre-entry closes. Funding switched from eight-hour to hourly observations on June 8. The expanding funding classifier begins at entry.

### Price proxy and venue capacity

V1 approximates the venue price with USD spot times one plus the reported premium. D3 validation uses the closing price of each matched prior hour and excludes stale rows. D4 compares the mean of 24 hourly proxy marks to the reported daily mid on the candle-start date. Require complete, fresh UTC dates. Errors equal modeled price divided by reference price, less one, in basis points. Daily aggregation conventions may differ.

| Asset | Matched hourly closes | Signed hourly mean, bp | Hourly RMSE, bp | Largest absolute error, bp | Daily mids | Daily RMSE, bp | Largest absolute error, bp |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ETH | 4987 | -8.70 | 9.98 | 26.46 | 996 | 16.36 | 278.67 |
| BTC | 4987 | -9.04 | 10.39 | 27.25 | 996 | 11.47 | 160.93 |

The negative hourly means show that the modeled marks were lower on average over the matched sample. The comparison alone cannot isolate the cause. The largest daily deviations occur on 2026-01-31 for ETH and 2026-01-31 for BTC. See the [daily comparison](validation/source_clock.json). D3 covers only the last part of the window. Neither series validates the earlier mark or any actual liquidation level.

D4 has 1,009 depth dates and D5 has 1,026 USD open-interest dates per asset. Both stop on 3 April 2026. A dated row first applies the following midnight. For 6,095 hours the original flag indicates more than 48 hours since the final timestamp. The prior day is absent for 6,096 open-interest hours including the hour exactly on that boundary, and 6,504 depth hours including 408 hours from 17 earlier missing dates. The groups overlap. The original control similarly flags 3,974 hours. Slippage fields used for execution agree on shared dates. The reason these feeds stopped is unverified. No delisted series was padded with zero.

### Reserve and benchmark rates

D6, D7 and D9 use the last non-null DefiLlama generic APY snapshot strictly before each label. The following counts describe available observations across their captured histories. Age counts use the study clock irrespective of whether the source was active. USDC.e is used only until native USDC first becomes eligible on 29 June 2023 at 00:00. The study also examined the inactive USDC.e history.

| Input | Generic APY differs from base, snapshots | Nonzero reward snapshots | Available age over 24h, hours |
| --- | ---: | ---: | ---: |
| aave_v3_arbitrum_usdc_native | 77 | 77 | 83 |
| aave_v3_arbitrum_usdce | 0 | 0 | 1152 |
| ethena_susde | 0 | 0 | 22 |
| lido_steth | 0 | 0 | 105 |
| sky_sdai | 0 | 0 | 94 |

The model converts the generic annual percentage yield to an hourly rate using 8,760 hours per year. Study 0 used simple base APR with a limited observation age. Incentives, availability and whether returns compound this way remain unverified. USDC.e and native USDC switch at face value without a conversion cost. The reserve comparison includes 30,504 credits. Its first credit is $5.04. The strategy has 30,503 accrual intervals with an initial equity change of −$7.89.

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

D8 uses FRED DTB3. A fractional 360-day discount d gives a 91-day holding-period return of 91d / (360 − 91d), compounded over 91 × 24 hours. Nonobservations are skipped, with a one-calendar-day lag. December 11 is the last used date. The legacy table calls the row tbill_bey. The calculation uses holding-period growth. None of the comparison series includes investor-specific access costs or taxes.

### Transfer, event and rule evidence

D10 keeps the supplied 176 historical deposit links and 840 consecutive block gaps across 14 windows, ending 2026-09-15. All historical credit identifiers match distinct transaction hashes. This check uses the inherited data. It cannot verify the completeness of older attempts. The original sweep concerns the sampled contract starting December 2, 2023. It cannot describe the service of another contract.

The October 15 extension took the final Arbitrum block at or before 00:00 and the next 3,000 blocks. All 6 matching transfer logs had unique credits with identical transaction hashes and amounts. The archived join file and request log preserve the matches and 6 ledger queries. The analysis includes 60 additional gaps from consecutive timestamps with one-second granularity. These observations can miss slow or unmatched deposits. The sample has no measured Aave redemption-submission delay.

[Incident register](../inputs/registry/census.json) and [eligibility](validation/event_selection.csv) preserve event types, the floor-hour anchors, and the next modeled shock hour. Arbitrum's [November 18 notice](https://status.arbitrum.io/cmwmb4jwp01yx13ntullyvg70) records degraded performance. Arbiscan-only alerts are excluded. [Hyperliquid notices](validation/notice_reconciliation.csv) describe maintenance. Neither page is a complete trade or credit history.

The saved Hyperliquid feeds contain 10 incident records and 50 scheduled maintenance notices. The sealed design retained 3 inherited dates for the overlap and added one Arbitrum degradation and 13 scheduled upgrades for the extension. The other 9 incident records, including 2 marked major, and 37 earlier scheduled notices fall outside that selection. The tests cover the registered dates only.

The official API delay update records **29 July 2025, 14:10–14:47 UTC**. The update text states the interval. Its display time matches the start, while the separate started_at field differs. The inherited anchor is **30 July 2025, 12:00 UTC**, 22 hours later than the floored incident hour. The inherited case is a conditional stress test. It does not simulate the documented time of the incident. The 15 August 2024 network upgrade ended near the missing 13:00 UTC funding label. The timing alone cannot establish cause.

The [notice table](validation/notice_reconciliation.csv) covers only the 60 Hyperliquid records. The [event register](../inputs/registry/census.json) tracks Arbitrum separately using the archived third-quarter and fourth-quarter records. It separates Arbiscan explorer alerts from the [18 November Arbitrum One degradation](https://status.arbitrum.io/cmwmb4jwp01yx13ntullyvg70) included in the stress tests.

[Registered dates and first shock hours](validation/event_selection.csv) · [Incident and maintenance coverage](validation/source_clock.json)

The [full source clock](validation/source_clock.json) separates reported feed timestamps from when the model used them. The 12 December notice leaves 63 hours, outside the registered horizon rule. No source entry was used to add a new scenario during this review.

D11 uses venue metadata and public rules captured at retrieval. See the [data guide](../DATA.md). Initial maximum leverage in the lowest notional tier was 25× ETH and 40× BTC in the snapshot. V1 uses 2% maintenance on both instruments and a fixed 4.5 bp taker fee. The formulas simplify actual tiering, oracle behavior and account terms. No continuous historical fee verification is claimed.
