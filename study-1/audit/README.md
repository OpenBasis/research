# Study 1 · Review record

**2 rounds · 9 findings addressed**

The first submission failed review even though its calculations rebuilt successfully. The second passed all nine criteria after seven corrections. Round 2 also identified two minor issues. OpenBasis corrected those items and checked them internally after the verdict.

[Study overview](../README.md) · [Sealed criteria](../DESIGN.md) · [Report](../results/REPORT.md) · [Publication notes](../PUBLICATION-NOTES.md)

## What each decision covered

| Round | Internal revision | Decision · reader edition | Response · reader edition |
| --- | --- | --- | --- |
| 1 | `6ed3d4eefb10ad9e82c64d017b078af82da971eb` | [FAIL](round-1/AUDIT_RESPONSE.md) · 15 December 2026 UTC. Three major and four minor findings. Criteria S1, S3, S4, S5 and S9 failed. | [Response to all seven findings](RESPONSE.md) |
| 2 | `66b4549160b6936d081cb83fb66ef6dd1438596b` | [PASS](round-2/AUDIT_RESPONSE.md) · 16 December 2026 UTC. S1–S9 passed. Two new minor findings. | [Corrections and internal checks](ROUND_2.md) |

Dates above use the UTC day each decision was recorded. The PASS applies to the second submission. The later corrected draft is revision `a0f6cee498d64e20919299548440cd5959dad4b1`. The review did not extend to the public export.

## Who reviewed the work

OpenBasis used separate preparation and review roles within one process. A member of the OpenBasis team who works as a quantitative trader at a hedge fund subsequently examined the technical review in detail for both rounds. Both stages formed part of OpenBasis’s internal research process.

The technical reviewer issued both verdicts. The trader participated as an OpenBasis team member. This internal review implies no endorsement by the hedge fund and provides no third-party assurance. In the historical records, “independent” refers to checks run separately from preparation.

### Full review records

The reader editions above summarize the review scope. Each transcription below preserves the original review disclosure, including who conducted the technical checks, and identifies the publication edits.

| Round | Technical verdict and disclosure | OpenBasis response |
| --- | --- | --- |
| 1 | [FAIL · full transcription](round-1/AUDIT_RESPONSE.transcript.md) | [Response to seven findings](RESPONSE.transcript.md) |
| 2 | [PASS · full transcription](round-2/AUDIT_RESPONSE.transcript.md) | [Subsequent corrections](ROUND_2.transcript.md) |

## What changed

### Round 1 · Retested and resolved in Round 2

| Finding | Severity | Challenge and response |
| --- | --- | --- |
| R1-M01 | Major | The summary attributed the whole extension price loss to relative price moves. A reconciliation showed that unhedged ETH earned through staking accounted for $18,433.34 of the $18,625.09 loss. The revision also traced the repeated purchases and risk reductions in all 59 halted paths. It did not establish what another hedge would have earned. |
| R1-M02 | Major | The registered event dates differed from the source notices. OpenBasis reconciled all 60 Hyperliquid records, reported the omissions and identified a 22-hour difference for a July 2025 incident. The original stress dates stayed fixed. The shifted test cannot establish the outcome at the official incident hour. |
| R1-M03 | Major | The report needed evidence for the reserve rate and access to cash. OpenBasis measured the rate-field difference, checked observation timing and compared modeled requests with prior liquidity snapshots. Those snapshots cannot establish whether withdrawals would settle. |
| R1-N01 | Minor | The report now distinguishes USDC face units, marked dollar values and the thresholds used during the depeg scenario. |
| R1-N02 | Minor | The source appendix now gives the direction and average size of the pricing errors alongside absolute and squared-error measures. |
| R1-N03 | Minor | The revised report generator reads counts from the evidence. The instructions clarify UTC, fixed benchmark data and the transfer queue. |
| R1-N04 | Minor | The report and assumptions clarify price shocks, market depth and open interest timing, block joins and the two transfer-time estimates. |

### Round 2 · Corrected and checked internally after PASS

| Finding | Severity | Challenge and response |
| --- | --- | --- |
| R2-N01 | Minor | The portfolio paid net funding in 3,521 hours. The equally weighted market rate was negative in 3,655 hours. The revised report labels the two measures separately. |
| R2-N02 | Minor | Two of 222 reserve requests exceeded the latest snapshot in the $2 million extension case. The revision identifies that portfolio size and distinguishes the 60 Hyperliquid notices from separate Arbitrum evidence. |

The two corrections affected five written documents. The remaining 71 outputs matched the second submission byte for byte. No third verdict was issued.

## What readers can check

The review used separate parsers for selected data and accounting checks. Some scenario replays reused the inherited engine. Both rounds used the same macOS arm64 environment. Cross-platform equivalence, later market depth, execution capacity and actual reserve access remain unverified.

| Evidence | Round 1 | Round 2 |
| --- | --- | --- |
| Tests proposed before inspecting the results | [Test plan](round-1/audit-evidence/notes/test_plan.md) | [Test plan](round-2/audit-evidence/TEST_PLAN.md) |
| Review receipts with evidence hashes | [Receipt](round-1/RECEIPT.json) | [Receipt](round-2/RECEIPT.json) |
| Historical result hashes | [68 files](round-1/submitted_hashes.json) | [76 files](round-2/submitted_hashes.json) |
| Reviewer build manifests | [First](round-1/audit-evidence/manifests/cold-audit-1-result_hashes.json) · [Second](round-1/audit-evidence/manifests/cold-audit-2-result_hashes.json) | [First](round-2/audit-evidence/manifests/cold-r2-1-result_hashes.json) · [Second](round-2/audit-evidence/manifests/cold-r2-2-result_hashes.json) |

The [Round 2 submission inventory](round-2/SUBMISSION.json) predates the verdict. The [reviewer comparison](round-2/audit-evidence/manifests/comparison_manifest.json) records the two rebuilds. One diagnostic queried an absent field. The [internal Round 2 comparison](checks/internal-round-2.json) gives the actual manifest hashes inside each build. The [later comparison](checks/internal-after-review.json) and [corrected draft hashes](checks/after-review-hashes.json) cover the two subsequent internal builds.

From the Study 1 directory, run the [comparison script](checks/compare.py) with standard Python 3.

```sh
python3 -I -S -B audit/checks/compare.py
```

This check compares the archived lists of hashes and verifies the checksums of the reader editions and historical transcriptions. It cannot authenticate private originals that readers do not hold or reproduce the underlying calculations.

## How to read the original documents

The full transcriptions and test plans preserve the historical wording, including intermediate conclusions and the status at submission, subject to the documented publication edits. The reader editions mark the added summaries. The summaries do not change the verdicts or findings. Read the later responses alongside them. For example, the first review’s interpretation of the reserve cutover was corrected in [the response](RESPONSE.md) and retested in [Round 2](round-2/AUDIT_RESPONSE.md).

The [record of public copies](checks/public-copies.json) lists original and public SHA-256 hashes and edit counts. The tokens `[REDACTED-WORK]` and `[REDACTED-PROJECT]` replace local directory roots. Historical file references appear as text where links would lead outside the release. Two comparison links point to relocated copies. Original references and line numbers describe the relevant historical submission. The project retains the original instructions, private files, raw logs and workstation-specific review scripts outside this directory. Each receipt refers to the original evidence, including material that was withheld.
