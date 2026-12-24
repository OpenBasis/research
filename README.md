# OpenBasis Research

We study what an ETH and BTC basis trade would earn, what could go wrong and which parts a reader can verify. Each study has its own design, evidence, source code and review history.

| Study | Question | Review record |
| --- | --- | --- |
| [2 · The Staking Hedge](study-2/) | How much of the gap between ETH held and ETH sold short could a daily check close while preserving the baseline return? | [1 round · 5 findings addressed](study-2/audit/README.md) |
| [1 · The Basis Trade Baseline](study-1/) | How much did a dollar of total starting capital earn after modeled costs, compared with leaving it in reserve? | [2 rounds · 9 findings addressed](study-1/audit/README.md) |
| [0 · ETH/BTC Perpetual Funding on Hyperliquid](study-0/reports/STUDY_0.md) | How much did a dollar of short exposure receive in funding? How long did shorts sometimes have to pay? | [2 rounds · 4 findings addressed](study-0/reports/STUDY_0.md#11-audit-process) |

## How to read the archive

[Study 2](study-2/results/REPORT.md) tested a daily check on the ETH earned from staking. In the historical simulation, the average value of unmatched ETH fell from 0.754% to 0.0039% of portfolio equity, a 99.48% reduction using unrounded figures. Annualized growth after modeled costs rose from 7.4100% to 7.6945%. The hedge earned less on 313 of 1,000 resampled paths. [Check the Study 2 figures](study-2/verification/README.md) from the repository root with Python 3.10 or later.

```sh
python3 -I -B study-2/verify.py
```

[Study 0](study-0/) describes gross funding on short notional. It measured a market rate and did not simulate an invested portfolio.

[Study 1](study-1/results/REPORT.md) follows both sides of the trade, margin, staking and the reserve. The full simulation finished ahead of the reserve. The reserve led over the added months. Its return on total capital has a different denominator from Study 0’s funding rate.

To [check the Study 1 calculations](study-1/verification/README.md) from this directory, use Python 3.10 or later.

```sh
python3 -I -B study-1/verify.py
```

The offline check uses the distributed results. [Study 1 source and tests](study-1/SOURCE.md) explain how to run the software checks, regenerate both figures and identify the inputs needed to rerun the historical model.

Use the individual study directory as the working directory for its commands. Start with the report and follow its tables back to the [design and review process](PROTOCOL.md). Each study identifies the inputs and checks that readers can access. A hash identifies the original file. It cannot restore a missing observation.

## Historical record

The [original Study 0 release](https://github.com/OpenBasis/research/releases/tag/study-0) retains its original layout. The files in [study-0](study-0/) are the same bytes. The old tag therefore has no `study-0/` prefix. Use the original tag for citations to the first release.

On 17 December 2026, OpenBasis [clarified how review works](https://openbasis.org/practice/). Separate roles prepare and challenge the work within OpenBasis. References to independent review in the preserved historical files describe that earlier terminology. The findings and verdicts stand.

[Research on the web](https://openbasis.org/research/) · [Practice](https://openbasis.org/practice/) · [Code license](LICENSE) · [Notice](NOTICE)

Historical research cannot establish live returns. OpenBasis accepts no deposits.
