# Study 1 · Publication notes

This directory contains the reader edition of a retrospective replication and extension. The original research archive includes raw responses, internal working files and historical evidence. The [publication record](data/RECORD.csv) lists all 829 tracked files in the corrected working revision, including each original SHA-256, disposition and public counterpart where applicable. The original private history is outside the public repository.

## Which record governs which claim?

| Event | Internal record | What it establishes |
| --- | --- | --- |
| Operating control | `70333fc13fcd1d69bfc46d1389eb7eb75830619a` | The version of V1 used for the comparison. Its earlier results were known. Later strategy variants are outside the study |
| [Design and seal](SEAL.md) | `71c2266731cc3696d8dbab57044604896e62cb3e` | The internal design-only commit on 15 December 2026 at 15:10:59 UTC preceded the new calculations. No Study 1 design amendment followed |
| [First submission](audit/round-1/AUDIT_RESPONSE.md) | `6ed3d4eefb10ad9e82c64d017b078af82da971eb` | FAIL with three major and four minor findings |
| [Second submission](audit/round-2/AUDIT_RESPONSE.md) | `66b4549160b6936d081cb83fb66ef6dd1438596b` | PASS on all nine criteria. The seven previous findings closed. The review also recorded two minor issues |
| [Corrected study](audit/ROUND_2.md) | `a0f6cee498d64e20919299548440cd5959dad4b1` | Two clarifications and an updated review account. Five written documents changed. The 71 other outputs matched the reviewed revision byte for byte |

The [design](DESIGN.md) retains its original SHA-256, `e9540bd40d756470cc771a48867a9448c02b259af103a275360dbe3ac52e1bc5`. These identifiers allow comparison with a copy of the original evidence. They cannot prove the sequence of a private history to someone without that history. The public commits record the preparation of this edition.

## What was included or withheld?

| Treatment of original files | Count | Meaning |
| --- | ---: | --- |
| Original | 134 | Exact bytes, including some relocated comparison records |
| Edited | 13 | The reader introduction, five research documents, six review documents and one pre-seal decision record |
| Extract | 7 | Five request logs summarized in one table, the operating ledger and the reserve request table |
| Withheld | 675 | Files retained outside this distribution, including captures, control data, internal process files, host logs and detailed diagnostics |

This count describes the source archive. Several inputs can produce a single public file. New verification code, reader guides and checksums also have no original counterpart.

### Market and operational data

We have not established redistribution rights for the complete set of third-party responses. The distribution omits raw captures, normalized provider histories, copied source documents, the inherited data archive and detailed source tables. The [source register](inputs/registry/sources.json), [request history](data/REQUESTS.csv) and [input hashes](inputs/inputs.json) identify the sources, timing and bytes. The index itself is unchanged. Of its 659 entries, 49 are supplied in their original form. Historical paths inside registers, source files, checks and receipts refer to the original environment.

The [hourly extract](verification/equity.csv.gz) preserves the UTC time, two account values and portfolio funding from the original ledger. It excludes raw input columns. The [request flags](verification/reserve-requests.csv) omit the underlying pool balances. These modeled series can still convey information about underlying rates. The full hourly exposure file is withheld because its units and values would reveal a source price series. Aggregate attribution and stress evidence remain available. The two detailed hourly capacity logs are omitted. [Capacity summaries](results/checks/updated/capacity_summary.csv) and [scenario outcomes](results/tables/stress_battery.csv) remain available.

Individual sender and transaction identifiers, detailed credit matches and the original timing file containing example identifiers are withheld. Both the D10 summary and [timing estimates](results/validation/timing_seconds.json) retain their limitations. Public contract addresses and an event signature in the collection source define the protocol data queried. They are not participant records.

### Text, source and review

The original research documents were prepared before publication. The reader edition changes the headings and references, documents verification limits and adds [a map from claims to evidence](results/CLAIMS.md). Numerical tables in the report retain their original values. The last paragraph of the pre-seal decisions about internal document handling was removed and marked. The [technical trace](inputs/protocol/PRESEAL_TRACE.md), [coverage inventory](inputs/checks/capture.json) and [environment record](inputs/checks/environment.json) preserve their pre-calculation status, including checks still pending at the time they were written.

OpenBasis used separate preparation and review roles within one process. The [review record](audit/README.md) sets out the criteria, evidence, findings and responses for each round. The project owner oversaw the review. Neither verdict provides human certification or third-party assurance. The four reader editions summarize the scope of each verdict or response and link to the [full transcriptions](audit/README.md#full-review-records). The transcriptions preserve the original review disclosures, decisions, limitations and responses. Historical links between those documents may open the corresponding reader edition. The [change record](audit/checks/public-copies.json) lists the hashes for both editions, masked workstation paths and changes to historical references. The [publication record](data/RECORD.csv) maps the four source documents to their transcriptions. Original host logs, briefs and unredacted review materials remain outside the distribution. The second verdict did not assess the subsequent editorial changes or this publication copy.

Original source files include comments and output templates that refer to earlier drafts, historical tests and private paths relative to the original project. Run the [published checks](verification/README.md) in a clean copy. See [source and software tests](SOURCE.md) for the original dependencies, what can be regenerated and which checks need additional inputs.

## Verifying a download

[SHA256SUMS](SHA256SUMS) covers every tracked file in this directory except itself. The [historical output hashes](audit/checks/after-review-hashes.json) instead describe all 76 outputs of the corrected internal build. The reader edition supplies 61 of those outputs unchanged, five edited documents and two extracts. Eight original result files are withheld without a replacement at the same path. A matching checksum establishes consistency with its manifest. For provenance, also check the Git revision from which the download was made.

OpenBasis research software is released under the [Apache License 2.0](LICENSE). See the [notice](NOTICE). The license does not confer rights to redistribute external source material.
