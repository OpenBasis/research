# Study 1 · The Basis Trade Baseline

**Historical simulation · 23 June 2023 to 14 December 2026 UTC**  
[Full report](results/REPORT.md) · [Sealed design](DESIGN.md) · [2 rounds · 9 findings addressed](audit/README.md) · [Verify the figures](verification/README.md)

What would a dollar committed to the trade have earned after costs? The model bought ETH and BTC, shorted matching perpetuals on Hyperliquid and held a cash reserve in Aave v3 USDC on Arbitrum. We compared it with holding the entire starting balance of $2 million in that reserve.

| Measure | Baseline | All in reserve |
| --- | ---: | ---: |
| Ending value per starting dollar | $1.2826 | $1.1799 |
| Full history, annualized growth after modeled costs | 7.41% | 4.87% |
| Additional 2,121 hours, cumulative growth | 0.476% | 0.850% |

![During the full simulation a dollar grew to $1.2826 under the baseline and $1.1799 in reserve.](figures/one-dollar.svg)

**Why did the reserve lead in the added months?** Staking added ETH that the existing short did not cover. As ETH fell, the extra ETH lost $18,433 in value during the added hours, absorbing most of the $20,219 in net funding. [See the attribution and chart](results/REPORT.md#the-new-months-earned-less-than-the-reserve).

![From the September boundary the reserve rose 0.850% and the baseline rose 0.476%.](figures/extension.svg)

Both daily depth and open interest end on 3 April 2026. The simulation carried those observations through every added hour. Open positions were marked at the end without charging a final exit. Executable prices, reserve withdrawals and live returns remain unverified. The [report](results/REPORT.md) also covers the weaker comparison with sUSDe, drawdown halts and the loss under a prolonged venue outage.

## Check the results

From this folder, use Python 3.10 or later. These checks require no network access, credentials or additional packages.

```sh
python3 -I -B verify.py
python3 -I -B audit/checks/compare.py
```

The first command checks the files and recalculates headline figures from the published outputs. The second compares the archived review records. The two charts above use the [hourly balances](verification/equity.csv.gz). [Source and software tests](SOURCE.md) explain how to regenerate the original PNG figures. A complete replay of the historical model requires additional archived inputs, some of which are withheld. See the [data guide](DATA.md).

## Follow the evidence

| Question | Where to look |
| --- | --- |
| What did we expect? | [Four short answers](results/PUBLICATION.md) and [assumptions](results/ASSUMPTIONS.md) |
| Which observations and costs did we use? | [Data appendix](results/DATA_APPENDIX.md), [requests](data/REQUESTS.csv) and [rules](results/method/rules.json) |
| How do the charts and claims trace to calculations? | [Evidence index](results/CLAIMS.md), [source](SOURCE.md) and [result tables](results/tables/) |
| Which conclusions survived review? | [Findings and responses](audit/README.md), including the first FAIL and second PASS |
| What changed for publication? | [Publication notes](PUBLICATION-NOTES.md), [original records](data/RECORD.csv) and [public checksums](SHA256SUMS) |

## Research chronology

[Study 0](https://openbasis.org/research/0/) measured funding per dollar short. The internal V1 policy predates it. We knew the earlier results on overlapping dates when we [sealed this replication](SEAL.md) on 15 December 2026. We kept the operating policy fixed, refreshed the inputs and extended the sample. Both portfolios carried their positions through the 17 September 2026 boundary. The test is retrospective.

The first review raised seven findings. The second review closed those seven and identified two further minor issues. OpenBasis corrected both after the second verdict and checked the revisions internally. The PASS covers the reviewed revision. Preparation and review were separate roles within OpenBasis.

[OpenBasis Research](https://openbasis.org/research/) · [License](LICENSE) · [Notice](NOTICE)
