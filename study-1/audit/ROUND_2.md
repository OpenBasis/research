> **Reader edition** · [Full response and original review disclosure](ROUND_2.transcript.md) · [Review record](README.md)  
> OpenBasis added the summary for publication. Status statements and file references refer to the original submission. The linked transcription preserves the original disclosure and lists the publication edits.

---

# Study 1 · Review outcome and corrections

**Round 2 passed all nine criteria on `66b4549160b6936d081cb83fb66ef6dd1438596b`.** The written verdict applies to that revision. The research director subsequently clarified two items. The verdict does not cover those clarifications.

| Round | Reviewed revision | Decision | Findings |
| --- | --- | --- | --- |
| [1](round-1/AUDIT_RESPONSE.md) | `6ed3d4eefb10ad9e82c64d017b078af82da971eb` | FAIL | Three major and four minor. [Responses](RESPONSE.md) address each item. |
| [2](round-2/AUDIT_RESPONSE.md) | `66b4549160b6936d081cb83fb66ef6dd1438596b` | PASS | All seven earlier findings resolved. Zero blockers, zero major findings and two new minor findings. |

[Receipt](round-2/RECEIPT.json) · Review evidence (`round-2/audit-evidence/`) · [Reviewed manifest](round-2/submitted_hashes.json) · [Current manifest](checks/after-review-hashes.json)

## R2-N01 · S5 · Accepted and corrected

The earlier wording put the number of negative market-rate hours next to portfolio cash flows. The full report (`../results/REPORT.md`) now distinguishes the two.

| Funding measure | Negative hours | How to reproduce |
| --- | ---: | --- |
| Portfolio net cash flow | 3,521 | Count negative values of `funding` in the ledger (`../results/tables/operating_ledger.csv.gz`). |
| Equally weighted ETH/BTC market rate | 3,655 | Count hours when the average of `P_FUND_E` and `P_FUND_B` is negative. This is the inherited decomposition field (`../results/tables/decomposition_2m.json`). |

Both measures were negative in 3,461 hours. Only the market rate was negative in 194 hours and only the portfolio flow was negative in 60. The difference of 134 in the totals therefore represents 254 hours with different negative flags. Net funding stays at $390,504.26. No posting or return changed.

## R2-N02 · S1, S3 and S6 · Accepted and corrected

The short draft (`../results/PUBLICATION.md`), report and appendix (`../results/DATA_APPENDIX.md`) identify the $2 million portfolio. The check compares each immediate base request (`../results/checks/updated/transfer_events.csv.gz`) in the extension with the latest strictly earlier native USDC observation (`../inputs/evidence/support/normalized/defillama/aave_v3_arbitrum_usdc_native.json`).

| Starting capital | Requests | Larger than the latest snapshot |
| --- | ---: | ---: |
| $500,000 | 215 | 0 |
| $2 million | 222 | 2 |
| $5 million | 208 | 6 |

The comparison cannot determine whether a withdrawal would have settled. The report, appendix and claim index (`../results/CLAIMS.md`) also separate the 60 Hyperliquid notices (`../results/validation/notice_reconciliation.csv`) from the Arbitrum evidence (`../inputs/registry/census.json`). The registered November 18 degradation remains in the stress cases (`../results/validation/event_selection.csv`). No event was moved or added.

## What was verified

> **Response summary.** OpenBasis subsequently examined the review findings and completed two further clarifications.

The two builds on the same macOS arm64 platform produced matching 76-file manifests. The review included independent balance checks and reused the inherited engine for some scenario replays. The work provides no external human certification. Reproduction on other architectures, live execution capacity and redemption liquidity remain unverified. Every added hour relies on 3 April 2026 observations for depth and open interest.

One review log (`round-2/audit-evidence/logs/r2_audit_new_products_and_claims.log`) prints a false comparison because the script requests an absent top-level `result_hashes_sha256` field. The [original build record](checks/internal-round-2.json) stores each hash at `builds.one.manifest_sha256` and `builds.two.manifest_sha256`. Both match the reviewed manifest, as do both reviewer manifests. The original files are preserved verbatim.

The report generator (`../code/render.py`) carries the two clarifications and review status. The director’s check (`../records/after-review/check.py`) verifies the claims against the original series and rejects any change to the other 71 outputs. The five changed outputs are the report, source appendix, summary, assumptions and claim index. The design, source data, method, economic comparisons and scenarios remain fixed.

The common standard permits a PASS with minor findings recorded. These disclosure corrections do not require another strategy run for review. The rebuilds used to check the edited draft are internal verification. The project owner retains the release decision.
