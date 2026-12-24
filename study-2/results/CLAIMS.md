# Study 2 · How to check each claim

[Report](REPORT.md) · [Verification guide](../verification/README.md) · [Design](../DESIGN.md) · [Review](../audit/README.md)

A is the refreshed baseline. B adds the daily hedge. C adds the purchase screen alone. D applies both changes. The primary comparison is B against A at $2 million. Use the unrounded records for all differences. A basis point is 0.01 percentage point.

| Claim | Published evidence and calculation |
| --- | --- |
| Annualized growth | From the [case table](cases.csv), select the history rows. For each arm divide ending marked equity by $2 million, raise that ratio to 8,760 / 30,504 and subtract one. Multiply the difference B minus A by 10,000 for basis points. Compare the result with the [decision](decision.json). |
| Unmatched ETH | The hourly measure is the absolute ETH unit gap times the spot price, divided by equity. Use the full-history averages in the risk column of the [case table](cases.csv). Divide B by A, subtract that ratio from one, then multiply by 100. The [joint comparison](joint.json) checks common active periods. The public averages do not expose the hourly price inputs. |
| Why returns changed | Compare [historical components](historical.json) and [periods](periods.csv). Separate price changes on staking units, newly earned staking units, ordinary matched positions, funding, reserve interest and costs. Individual rounded components may not sum to the total. |
| Participation and controls | Compare total deployment and ordinary matched deployment separately. See the [primary checks](decision.json), [order records](../verification/tickets.csv), [sizing and capacity records](../verification/protocol.jsonl.gz) and [backing diagnostic](backing.json). |
| Resamples and the purchase screen | Match A, B, C and D by case. The [path statistics](paths.json) show ranked results and the [contrasts](contrasts.jsonl.gz) preserve paired comparisons. To isolate the hedge with the purchase screen in place, subtract C’s annualized growth from D’s on each of the 1,000 matching paths. Multiply each difference by 10,000 for basis points. Count the signs and take the median and arithmetic mean of those differences. The difference of separately ranked fifth percentiles need not equal the fifth percentile of paired differences. |
| Outage and transfer risk | Measure the trough loss from each portfolio’s pre-shock mark. Check for ties across outages that share that mark. Keep these losses separate from drawdowns measured from simulated closes. See [stress results](stress.json), [transfer comparisons](transfer_comparisons.json) and the [underlying measures](measurements.jsonl.gz). |
| Scale, comparator and cost assumptions | Check the [sensitivity results](sensitivity.json), [comparator observations](comparators.csv) and [dated period returns](periods.csv). The sUSDe series starts later than the full history. |
| Integrity and access | The [source register](../data/source.csv) identifies the original revision’s files. The [product inventory](../data/products.json) identifies the reviewed internal outputs. See [publication notes](../PUBLICATION-NOTES.md) for omitted material and verification limits. |

## Figure 1 Equity difference

Read the [hourly series](equity.csv.gz) in time order. Subtract A from B in dollars at every mark. On 17 September 2026 at 14:00 UTC the difference was $5,669.33. At the last mark it was $23,734.60. The increase between those marks, divided by the final difference, was 76.11%. Both portfolios continued across the boundary.

## Figure 2 Paired differences

Use the 1,000 F7 pairs in the [case table](cases.csv). For each path, subtract A’s annualized growth from B’s, multiply by 10,000 and sort the differences. There were 313 negative values, 687 positive values and no ties. The median was +14.00 basis points. The exercise reuses observed blocks of time. The counts cannot supply a probability of future outperformance.
