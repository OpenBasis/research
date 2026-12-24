# Study 2 · The Staking Hedge

**Historical simulation · 23 June 2023 to 14 December 2026 UTC**  
[Full report](results/REPORT.md) · [Sealed design](DESIGN.md) · [1 round · 5 findings addressed](audit/README.md) · [Check the numbers](verification/README.md)

If a portfolio stakes one ETH and shorts one ETH, what happens when it earns another 0.01 ETH? [Study 1](https://openbasis.org/research/1/) matched the ETH we bought with a short position. Staking added more ETH, leaving those rewards exposed to changes in the ETH price. Study 2 tested a rule that checked the gap daily and could increase the short when trading limits allowed.

In the $2 million historical simulation, the value of ETH left unmatched by the short averaged **0.753853% of portfolio equity** under the baseline and **0.003904%** under the daily rule. That was a **99.48% reduction**.

After modeled costs, annualized growth was **7.6945%** with the daily rule and **7.4100%** with the baseline. The daily rule finished **$23,734.60 ahead** in marked equity. The final 2,121 hours accounted for 76.11% of that difference. We already knew about the losses on unhedged rewards in that period when we designed the test.

| Full history | Study 1 baseline | Daily hedge |
| --- | ---: | ---: |
| Ending value per dollar | $1.2826 | $1.2945 |
| Annualized net growth | 7.4100% | 7.6945% |
| Average unmatched ETH as a share of equity | 0.753853% | 0.003904% |
| Maximum drawdown from hourly closing peaks | 0.5937% | 0.1277% |

![The difference in equity between the two portfolios ended at $23,734.60. Of that amount, $18,065.27 accrued after 17 September 2026 at 14:00 UTC.](figures/hedge-advantage.svg)

**What did the hedge give up?** Hedging the rewards also gives up some of the upside when ETH rises. The daily rule trailed the baseline in 2024 and in 313 of 1,000 alternative histories drawn from the same data. In the worst simulated venue outages, losses from the pre-shock mark reached 15.57% for the daily rule and 15.55% for the baseline.

![The daily hedge earned less on 313 resampled paths and more on 687. The median difference was 14 basis points a year.](figures/paired-resamples.svg)

Both portfolios still held open positions at the final mark. The simulation excludes the costs of closing them. We carried market depth and open interest forward from 3 April 2026. No live trades tested execution or access to reserve cash.

## Check the numbers

From this directory, use Python 3.10 or later. The check runs offline.

```sh
python3 -I -B verify.py
```

Readers can [check selected calculations](verification/README.md) from the published results. A full replay requires [raw market data and prepared inputs](DATA.md) and [intermediate records](SOURCE.md) that remain private.

## Follow the evidence

| Question | Where to look |
| --- | --- |
| What did the study require before it ran? | [Design](DESIGN.md) and [seal record](SEAL.md) |
| Where did the gain come from? | [Report](results/REPORT.md), [evidence guide](results/CLAIMS.md) and [period comparisons](results/periods.csv) |
| Which cases went against the hedge? | [All cases](results/cases.csv), [resamples](results/paths.json) and [stress scenarios](results/stress.json) |
| What did the review challenge? | [Criteria, findings and responses](audit/README.md) |
| What changed for publication? | [Publication notes](PUBLICATION-NOTES.md) and [checksums](SHA256SUMS) |

[Study 2 release](https://github.com/OpenBasis/research/releases/tag/study-2) · [Working paper 2026-03](https://github.com/OpenBasis/research/releases/download/study-2/openbasis-wp-2026-03.pdf) · [Research index](https://openbasis.org/research/)

OpenBasis Maintainers · 24 December 2026. Text available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Research software under [Apache 2.0](LICENSE). Historical results cannot establish future returns.
