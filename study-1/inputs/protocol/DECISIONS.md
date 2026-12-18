> Publication copy of the pre-seal decisions. One final paragraph on internal document handling and handoff is omitted. All methodological decisions are retained. Original SHA-256 `188aff62bdb3ba37fa7005f14dcf9eb104c941459d835a1e3d6fc1cd5d969527`.

# Study 1 · Implementation decisions before sealing

**OpenBasis Research · 15 December 2026 · Director’s working record**

This document records the director’s position for the draft design. It does not seal a study, revise the archive or issue a verdict. The builder traced the V1 source before any new performance work. The replication target is what the post-audit V1 code actually does. Preserve the differences from its September specification in the new design. The reviewer can challenge each decision.

## D01 · Data and time

The control is commit `70333fc13fcd1d69bfc46d1389eb7eb75830619a`. The control and refreshed runs use separate raw roots. Refetch D1–D9 for the full vintage, retain unedited replies, compare overlapping records, retain dated D10 lineage with explicit extensions, and refresh D11 and the event census. Keep the September observations and hashes for the control even if the vendor later revised records.

Require complete acquisition for both assets. The planned last V1 hour is 2026-12-14 23:00 UTC. Verify two D1 payments in the corresponding hour and two D2 closes from the preceding candle. V1 starts at 00:00 UTC on 2023-06-23. Test the first candle from 23:00 UTC on 22 June. Reject a conflicting duplicate and investigate identical duplicates. Require the exact endpoints even when maxima extend beyond the cutoff. Keep data post-cutoff outside all calculations. In the archived warm-up, both funding files progress in eight-hour steps through 8 June 2023 at 00:00 UTC and then in hourly steps. Inventory this separately from in-study gaps. Check that the warm-up supplies a prior premium and the necessary spot history. A failed request cannot prove absence.

Reference conventions are in the [Coinbase candle schema](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles) and [Hyperliquid historical funding interface](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals#retrieve-historical-funding-rates). The payment timestamp can lag the scheduled hour. The simulation treats the payment as available in its floored hour. A study using hourly proxy marks cannot establish exact subhour execution.

## D02 · Accrual and price conventions

- V1 uses the prevailing Coinbase close as a proxy for the [funding oracle](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding) and spot times one plus the premium as a proxy for the perp mark. Validate on the actual D3 overlap. Add the D4 mid-price comparison required by the original design, over like dates only. Call it a diagnostic, with the aggregation basis stated. No modeled mark is proof of a fill or a venue [liquidation price](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/liquidations).
- Generic `apy` is the input in the archived code. Its compounded interpretation is a convention, even where an adapter publishes a linear base rate. Preserve it for both sides of the comparison. Track `apyBase`, `apyReward`, missing snapshots and the age of carried observations as evidence. Study 0’s base-only method stays separate. Do not equate reported rates with realized cash income.
- The archived first native observation is stamped 2023-06-28 23:00:59.543 UTC. The first eligible native hour is 2023-06-29 00:00 UTC under the strict prior-observation rule. Check that timestamp again in the refreshed series. Do not force a midnight switch on 28 June. Report the assumed face-value transition, reserve capacity and absent conversion costs.
- The strategy pays initial costs at row zero and starts accrual at row one. Its floor credits row zero. Show the difference in accrual counts and the initial floor credit explicitly. Use T labels, including entry, in the original APY formula. Accrue stETH units before marking their price move. Maintain the correct previous-hour balance for every cash flow.
- Label pre-window spot normalization and the expanding first 168 funding rows in the regime classifier. Require warm-up spot history before the first necessary return. Check daily cutoffs on the loader actually used by the registry.

## D03 · Trading and risk

- Freeze ordinary choices from the first stale funding or spot row. Retain the two-hour counter, valuation marks and valid cash flows, due credits and applicable liquidation checks. A missing funding cash flow contributes a modeled zero and remains flagged missing. Keep stale depth or open interest separate from the decision gate. Report all missing and over-age intervals as well as V1’s original flag.
- Preserve the literal margin coefficient `0.2945 + 1.5 × 0.02 × (1 + 0.2945)`. Do not replace it with an exact one-third. Preserve top-up netting, the 1% pad, the 2% excess threshold over target, the 95% funding check and 0.005 cushion. The 15% bound is on posted funds.
- The effective loss measure is venue equity times the USDC mark plus the **sum of absolute per-asset dollar mismatches** plus half the short notional. Keep the original fresh-state trim loop and its numerical tolerance. The risk trade does not itself withdraw pro rata margin. Report stale exposures separately, preserving any excess. Verify post-cost fresh states to the original one-cent reporting tolerance.
- Staleness pauses the 168-observation re-arm counter. Do not describe the observations as necessarily consecutive clock hours. A halt is simulated, with pending transfers still tracked. It does not certify key permissions or live operator behavior.

## D04 · Routes and stress

Keep the archived D10 sample dates and its first-activity evidence for the specific contract only. Extend the quarterly sampling rule by 15 October 2026 at 00:00 UTC. This is the only additional quarterly 15th through the proposed endpoint. Use the same first 25 qualifying transfer logs in the 3,001-block window, 61 individual block timestamps and V1 match rule. Preserve unmatched transfers, ambiguous ledger matches, duplicated credits and retrieval failures. Confirm new window eligibility before including it. Recheck the event census through the endpoint. Do not assume that previous documentation covers the extension.

Normal modeled delay is zero hourly buckets and stressed delay is two. Each submission allowance is five seconds. Consecutive block gaps proxy inclusion. Only matched transfer-block to ledger-credit intervals measure that segment. Keep the convolution assumption explicit and disclose the limits of the timing evidence.

| Component | Operated V1 convention to preserve |
| --- | --- |
| Anchors | Headroom divided by short notional. Require positive shorts and the original date filters for headroom selections. Select the median and three lows separated by more than 168 hours. Record skipped, merged and shifted historical anchors with reasons, current exposure and actual horizons. |
| F1–F3 | Test both routes. Largest and market gaps of ±5%, ±10% and ±15%, market ramps of +20%, +30%, +40% and +50% over 24 hours, then replay both directions at 1, 4 and 24 hours. Original code runs 168 hours **including** the event. No claim of 168 further hours. Require no liquidation on either path. |
| F4 | Freeze venue equity after the first outage hour’s funding and mark. Model 30 and 90 days with 0% and 50% recovery and a subsequent week, plus permanent loss through the end. Test trough and terminal loss against the actual pre-shock bound. Verify halt and re-arm behavior. |
| F5 | Apply 2% and 5% depegs and a separate zero-floor case for 30 days plus a recovery week. No combined depeg-and-zero-floor scenario was run by this code. Measure amplification against the base path with pending transfers in exposed USDC. Limit is one percentage point over proportional loss. |
| F6–F7 | Double modeled trading costs once. Independently check 1,000 circular 168-hour joint block paths using PCG64 children spawned from seed 20230623. Preserve chronological open interest. Verify every path status and reconcile the path ledgers without changing the engine’s decisions. |
| F8 | Preserve 2, 4 and 8-hour stress delays, one and two failed landings, the four-slot queue and event overlays. Reconcile requests, actual attempts, refunds, overflow, reuse of reserve funds and gas. Show incidents without enough horizon. |

The old written design and executable stress definitions differ. Compare them explicitly. A test absent from the implementation cannot receive a coverage claim. If the reviewer determines a difference prevents certification, preserve that finding. No scenario or rule change based on observed returns is authorized.

## D05 · Audit and release

Preserve the S1–S9 economic and engineering tests. Instrumentation may expose capacity constraints, check the per-path ledger and record claim lineage without changing the trading decisions. Compare the instrumented and original state histories on the same inputs. Count ties and identify constraints by recorded decisions, avoiding unsupported causal claims from aggregate proxies. Keep the comparison test separate from the credibility of a faithfully measured negative result.
