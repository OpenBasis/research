# OpenBasis Research

We study what an ETH and BTC basis trade would earn, what could go wrong and which parts a reader can verify. Each study has its own design, evidence, source code and review history.

| Study | Question | Review record |
| --- | --- | --- |
| [0 · ETH/BTC Perpetual Funding on Hyperliquid](study-0/reports/STUDY_0.md) | How much did a dollar of short exposure receive in funding? How long did shorts sometimes have to pay? | [2 rounds · 4 findings addressed](study-0/reports/STUDY_0.md#11-audit-process) |
| [1 · The Basis Trade Baseline](study-1/) | How much did a dollar of total starting capital earn after modeled costs, compared with leaving it in reserve? | [2 rounds · 9 findings addressed](study-1/audit/README.md) |

## How to read the archive

[Study 0](study-0/) describes gross funding on short notional. It measured a market rate and did not simulate an invested portfolio.

[Study 1](study-1/results/REPORT.md) follows both sides of the trade, margin, staking and the reserve. The full simulation finished ahead of the reserve. The reserve led over the added months. Its return on total capital has a different denominator from Study 0’s funding rate.

To [check the published calculations](study-1/verification/README.md) from this directory, use Python 3.10 or later.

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
