# Study 2 · Publication notes

[Overview](README.md) · [Design](DESIGN.md) · [Report](results/REPORT.md) · [Review](audit/README.md) · [Verification](verification/README.md)

## Which work came first?

[Study 1](https://openbasis.org/research/1/) showed that ETH earned from staking could lose value when it remained outside the short position. We knew the historical result, including the final 2,121 hours, when we set this test. Study 2 uses the same market history. Its contribution is to isolate the daily adjustment and to test a separate screen on ordinary purchases. This is a retrospective comparison.

| Record | Private revision | Scope |
| --- | --- | --- |
| [Design and seal](SEAL.md) | `e6dca68f9061a378b9353d5e44768e1dc1e662b4` | The design was the only file at 05:58:17 UTC on 22 December 2026. Its printed date uses Pacific time. No later design amendment. |
| First proposal | `a2c2d34f157b3f9e0c97f69f1571b164717f6255` | Our team examined this version before we made the two reporting corrections. |
| Reporting correction | `6cd73573966567ac6ff0cc6a94b09e572939bee6` | Repaired the cost window for first-hour outage halts and supplied missing transfer comparisons. Trading decisions were unchanged. |
| [Reviewed submission](audit/README.md) | `21e72e5d4a42d9ffbc4671cdab278ca076bded1d` | One written PASS covering nine criteria. OpenBasis assessed five minor findings and accepted the documented limitations. |

Earlier dates come from the private project record. A public Git timestamp dates the publication work. Neither the private identifiers nor the published hashes prove the timing of private events without access to the original records.

## What we publish

We publish unchanged copies of 27 of the 32 tracked source files, including the sealed design, code and reference records. We keep five working documents private because they contain internal instructions, machine-specific details and references to our working files. The [source register](data/source.csv) lists all 32 files and their hashes. The [source guide](SOURCE.md) explains the original filenames and paths, including references to earlier studies.

The full submission inventory covered 19,355 files. During technical review, a rerun on the same machine with the same software and prepared Study 1 inputs reproduced all 8,769 outputs byte for byte. For publication, we prepared the report, figures, review summary and verification instructions. The [public verifier](verification/README.md) checks 22 submitted products against the [inventory of 8,769 outputs](data/products.json) and recalculates selected results. The [evidence guide](results/CLAIMS.md) connects our claims to the published tables.

We have yet to establish redistribution rights for all the original market data. We therefore keep the [raw observations and prepared inputs](DATA.md) private, along with detailed simulation records that could reveal those observations. We publish hourly portfolio values, results for each case and stress comparisons. Fresh data can differ from the original observations. The published files alone cannot reproduce the full simulation or establish whether the modeled trades could have executed live.

## How we prepared and reviewed the study

At OpenBasis, we assigned separate roles for preparing and reviewing Study 2. As part of preparation, we ran the simulations, tested the code on synthetic cases and used a separate ledger to check the arithmetic.

Our internal technical review returned a PASS on the revised submission. An external quantitative specialist then examined and approved that review. We count one review round and make no claim of independent replication or certification of the strategy.

We take responsibility for this publication. In the [review record](audit/README.md), we explain what the review covered, how we responded to all five findings and which limitations remain. We disclose that the reproduction guide was opened before the test plan was saved. We also correct two software version numbers in the original review. The calculations and verdict stand.

We keep the original review instructions, verdict, test plan, scripts and logs private because they contain internal communications and machine-specific details. We publish their hashes in the [review inventory](audit/records.csv). If you have a copy of a file, you can check it against its published hash. The hashes alone cannot identify the reviewer, show the full exchange or establish the order of the tests.

## Integrity and reuse

[SHA256SUMS](SHA256SUMS) covers the other files in this directory. The release supplies a separate digest file for the working paper and the study ZIP. Compare the [release](https://github.com/OpenBasis/research/releases/tag/study-2) with the cited revision before relying on a download.

The study report and written summaries are available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Research software is covered by the [Apache License 2.0](LICENSE) and [notice](NOTICE). These terms grant no rights to third-party market records.
