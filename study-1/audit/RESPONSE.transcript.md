> **Public transcription · [Review record](README.md)**  
> OpenBasis used separate preparation and review roles within one process. The project owner oversaw the review. The original titles refer to internal technical checks. Neither verdict provides human certification or third-party assurance.  
> Read status statements and file references as of the original document. The original is retained privately.  
> Original SHA-256 `ea08dc623a92b208850508b7cd99d20d8274ded3e8fe12ec536b966601f99ca7`  
> Publication edits · 27 historical links rendered as text.

---

# Round 2 · Response to the first review

**15 December 2026 · Private submission · Awaiting reviewer disposition**

The first review returned **FAIL** on `6ed3d4eefb10ad9e82c64d017b078af82da971eb`. S1, S3, S4, S5 and S9 failed. S2, S6, S7 and S8 passed. The two economic comparisons cleared their thresholds. The reviewer reported zero blockers, three major and four minor findings. All seven are submitted for verification below. Only the reviewer can decide whether they are resolved.

[Original review](round-1/AUDIT_RESPONSE.md) · [Receipt](round-1/RECEIPT.json) · Evidence supplied by the reviewer (`round-1/audit-evidence/`) · [First submission hashes](round-1/submitted_hashes.json) · Checks against that revision (`../results/validation/revision.json`)

The original review is preserved verbatim. It includes local paths that applied on the reviewer's machine. Use the repository-relative suffix after independent-review for the study files, at the reviewed commit. The submitted scripts, logs, manifests and test plan are grouped by type in audit-evidence. Some scripts import the study engine for replay and some contain absolute paths. Treat them as historical evidence. They are outside the build. The prior prompt and portable bundle remain in the private handoff. Their hashes appear in the receipt. The clean-session review was AI-assisted and owner-relayed. It carries no human or institutional certification.

## R1-M01 · Major · S5 and S9

**Accepted.** The short draft incorrectly assigned the entire combined price loss to a change in relative prices. The critical distinction is between the ETH units added by staking and the matched units on both legs. Paired reductions leave that extra ETH in the book. Each transition now has an explicit reconciliation, with accrual measured before the price move. The short draft (`../results/PUBLICATION.md`), full report (`../results/REPORT.md`) and assumptions (`../results/ASSUMPTIONS.md`) explain the consequence.

| Check | Evidence and result |
| --- | --- |
| Price attribution (`../results/validation/exposure.json`) · Hourly evidence (`../results/validation/exposure_hourly.csv.gz`) | Of the $18,625.09 extension price loss, $18,433.34 came from unhedged ETH and $191.74 from the two matched legs. The corresponding full-period losses were $21,467.05 and $1,254.38. Amounts round separately. |
| Historical book | The 812 paired risk trims included 45 in the extension. Zero base hours had both an ordinary purchase and a paired risk trim. At the peak unmatched-unit value, $47,138.93 measures the extra ETH at spot and $46,962.09 measures the difference with the short valued at the perp mark. The latter is the ETH term used by the loss test. |
| Registered downward shocks (`../results/validation/exposure_down.csv`) | The existing 120 downward F1 and 60 downward F3 trajectories match the submitted traces. The report separates ETH shocks from BTC-only gaps. Underlying returns remain present. |
| Resampled halts (`../results/validation/exposure_halts.csv`) | Replayed all 59 halted paths. All hashes matched. Each had repeated ordinary purchases and paired risk trims within the same hours. Between peak and halt the counts range from 173 to 563 hours. Path 659 cost $256,308.04. Path 347 reached $297,829.06. Fifteen paths exceeded the review's quoted upper value after whole-dollar rounding. |

**Qualification.** The 5% illustration assumes 15% venue equity and 40% short exposure. All 59 crossed 5% earlier, two were below it at the last observation before halting and 47 had an hour above it without a paired trim in the drawdown interval. The engine triggers a halt on an 8% drawdown. The cost range uses all fees, slippage and gas from the first hour after the highest recorded pre-halt equity through the halt, including exit. The separate simultaneous-hour subtotal excludes the peak and halt hours. Neither subtotal identifies what would have happened under a different hedge.

**Recheck.** Use the observer (`../code/checks/exposure.py`), compare the pre-trim test with actual actions and trace the cash flows against the original path hashes (`../results/checks/updated/f7_paths.csv`). Recompute the price identity independently from the ledger (`../results/tables/operating_ledger.csv.gz`).

## R1-M02 · Major · S1, S3 and S4

**Accepted.** The notice table (`../results/validation/notice_reconciliation.csv`) maps all ten incident records and fifty scheduled notices to a decision and reason. Section 5 of the [design](../DESIGN.md) fixes the three inherited dates. The registered additions cover only the extension. Nine other incident records and 37 earlier scheduled notices are outside that set. The 13 extension notices are accounted for, including the December notice that lacks the required horizon. A separate Arbitrum degradation is in the registered dates (`../results/validation/event_selection.csv`).

The official July update describes a 29 July 2025 API delay from 14:10 to 14:47 UTC. The inherited 30 July 12:00 UTC anchor is 22 hours later than the floored incident hour. Both timestamps and the feed metadata remain visible. The inherited case cannot establish the outcome at the actual event time. The August 2024 upgrade and funding gap coincide, with no established causal link.

**Recheck.** Join by source ID, trace the date conflict to the incident message and verify the original 17 dates, 16 eligible cases and two delay variants per eligible date. The correction concerns source coverage and labels. No dates were added, replaced or moved. An alternative stress date would require a new design decision and is outside this revision.

## R1-M03 · Major · S1 and S5

**Accepted with a clock correction.** Native observations (`../results/validation/reserve_native_observations.csv`) map each posted rate to its first and last eligible model labels. At 00:00 UTC on 29 June 2023 the last available native observation reported $17,196. The $4,751 observation arrived later that day and first applied at 00:00 on 30 June. The appendix (`../results/DATA_APPENDIX.md`) uses 30,360 active native hours for percentages. The 3,051 hours below $2 million and 4,666 below $5 million therefore represent 10.05% and 15.37%. The review's percentages refer to the full 30,504 labels. There were 171 native hours below $100,000.

The two low November snapshots applied to six modeled top-ups, two individually above the last observed amount. Snapshot data cannot tell us whether any specific withdrawal would have failed. The request log (`../results/validation/reserve_extension_requests.csv`) shows all 222 added-period requests, with no assumption that observed pool cash stayed fixed or would have been unaffected by the modeled deposits.

**Recheck.** Use strictly prior observations of the generic and base fields, with the original clock and compounding. The passive rate difference is 7.14 bp annualized. The six-day November window requested by the reviewer is labeled retrospective. Both comparisons use existing evidence without changing the registered comparator or creating another trading variant. See field checks (`../results/validation/source_clock.json`) and calculation (`../code/checks/sources.py`).

## Minor dispositions

| Finding | Response and verification |
| --- | --- |
| R1-N01 · S4 | The assumptions (`../results/ASSUMPTIONS.md`) and report explain 1:1 posting to USDC units, marking flows in dollars and comparing face units with dollar thresholds during F5. Check the inherited core (`../inputs/control/study/engine/core.py`). The amplification statistic alone cannot isolate causality. |
| R1-N02 · S1 | The appendix (`../results/DATA_APPENDIX.md`) now reports signed hourly means of −8.70 bp ETH and −9.04 bp BTC alongside RMSE and worst absolute errors. Compare the underlying panel (`../results/validation/panel.json`). |
| R1-N03 · S1, S2, S7 and S9 | The renderer (`../code/render.py`) reads capacity, stale-hour and coverage counts from the actual outputs and capture files. The run instructions (`../README.md`) identify UTC, fixed benchmark files and the queue comment. The inherited implementation is unchanged. |
| R1-N04 · S3, S4 and S5 | The report and assumptions explain the paired shock multipliers, dated depth, chronological open interest, premium discontinuities at block joins and the two timing estimates (`../results/validation/timing_seconds.json`). The measured median gap is 54.21 bp. Attributing it to a precise cause would require another experiment. |

## Boundaries for this review

All 659 sealed inputs, the design, the operating engine, the economic comparisons and the finite scenario catalog are fixed. The regression check (`../code/checks/revision.py`) protects the 62 original outputs outside the five draft documents and the extended source-clock file. It also checks that every original clock field remains identical. These internal checks support the next review. They do not decide its outcome.
