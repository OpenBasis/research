> **Public transcription · [Review record](../../../README.md)**  
> OpenBasis used separate preparation and review roles within one process. The project owner oversaw the review. The original titles refer to internal technical checks. Neither verdict provides human certification or third-party assurance.  
> Read status statements and file references as of the original document. The original is retained privately.  
> Original SHA-256 `6e24b59c0019f62b13bf3fa6fe3f274e4af26d9c9177d6070f594ef76aec9c01`  
> Publication edits · verbatim body with an added provenance notice.

---

# Independent Pre-Results Audit Test Plan · OpenBasis Study 1 · Round 1

Created before reading any files under `results/`, `BUILD_RECORD.md`, or `records/`.
Derived solely from `DESIGN.md`, `SEAL.md`, `README.md`, `inputs/protocol/*`, `inputs/registry/*`, `inputs/checks/*` (pre-seal), and `inputs/control/DESIGN.md` + `frozen_rules/rules.json`.

## Core Verification Checks Planned

1. **Chronology, Seal & Manifest Integrity (S9 / E5, E7)**
   - Confirm root commit `71c2266731cc3696d8dbab57044604896e62cb3e` contains only `DESIGN.md` (`e9540bd4...`), untouched through `HEAD` (`6ed3d4ee...`).
   - Confirm input commit `6bcfbcd2ad8afbd4a0bf336248214266b613deb3` binds `inputs/inputs.json` (`253f9bc4...`) and `inputs/` is untouched through `HEAD`.
   - Recompute SHA-256 of all 659 files in `inputs/inputs.json` and all files in `result_hashes.json`.
   - Diff `results/method/` and `code/` against `inputs/control/` to verify exact inherited engine/rules and inspect instrumentation/driver changes.

2. **Inputs & Provenance Recovery (S1 / E1, E2, E6)**
   - Reconcile D1–D11 from raw request ledgers and raw responses to normalized files.
   - Verify hourly UTC clock: warm-up from 2023-05-12, entry 2023-06-23 00:00Z (`1687478400`), split 2026-09-17 14:00Z (`1789657200`, 28,383 labels), extension 2026-09-17 15:00Z..2026-12-14 23:00Z (`1797289200`, 2,121 labels, total 30,504).
   - Check D1 settlement timestamp flooring, actual payment jitter distribution, duplicates/conflicts, and 3 missing hours per asset.
   - Check D2 candle open `t-1h` alignment, 10 recovered spot labels per asset vs V1 control, and revised candles (including ETH 2026-07-10 08:00 and all OHLCV fields).
   - Independently validate D3 perp-mark proxy on fresh overlap and D4 daily `mid_price` cross-check on complete fresh UTC days (counts, RMSE, max abs error in bps).
   - Independently verify D4/D5 coverage (2023-06-13..2026-04-03), 17 internal depth gaps, 1-day lag, V1 >48h stale flag (6,095h) vs true missing prior-day counts (6,096h OI / 6,504h depth), and node-index fill of missing depth nodes.
   - Independently check D6/D7/D9 strict prior availability (`τ < t`), native USDC cutover (`2023-06-29 00:00Z`), `(1+apy/100)^(1/8760)-1`, `apy` vs `apyBase`/`apyReward`, observation age/gaps, and V1 Sep 17 intraday snapshot difference.
   - Independently verify D8 FRED DTB3 `D+1` lag, non-observation skipping, and 91-day discount-to-hourly decompounding.
   - Check D11 docs/metadata and confirm `registry.yaml` actually controls loading (including benchmarks and exclusions).

3. **Mechanics, State Reconstruction & Accounting (S2 / E1, E2, E3)**
   - Independently revalue all 30,504 rows of `operating_ledger.csv.gz` from holdings and marks (counting spot, venue, reserve, pending once each) and reconcile against cumulative 8 PnL streams + $2M within `$1e-8`.
   - Reconstruct selected transitions from raw inputs without builder aggregation: row 0 entry & opening-row asymmetry, early OI-capped ramp, stale funding hours, recovered spot gap hours (first divergence vs V1 control), top-ups, trims/withdrawals, rebalances, LB checks (`venue_eq*q + |mismatch_eth| + |mismatch_btc| + 0.5*S <= 0.40*NAV` to $0.01 on fresh states; stale exceptions listed), halts/re-arms, split continuity, terminal holdings.
   - Verify literal `r = 0.2945 + 1.5*0.02*(1+0.2945) = 0.333335`, 15% posted margin cap, in-flight netting, and truncation invariance across all loaders (including `load_defillama_relpath`, regimes, benchmarks).

4. **Transfer Route Evidence & Queue/Refund Mechanics (S3 / E2, E3, E4, E6)**
   - Independently replay raw October 15, 2026 logs, 61 block timestamps, and HL ledger updates under V1 matching rule; check duplicates, nonmatches, ambiguities.
   - Independently compute p50/p95/p99 for block-gap proxy (900 gaps), credit lag (182 matches), discrete empirical convolution (+10s submission), and dependence upper bound using both NumPy linear interpolation and empirical CDF quantiles.
   - Trace an actual delayed top-up, failed landing, refund, 4-slot queue overflow, gas, and reserve reuse.

5. **Stress Battery F1–F8 (S4 / E3, E4, E6)**
   - Independently recompute all anchor selections (median + 3 lows >168h apart on `headroom/S`, plus F3 1h/4h/24h extreme anchors), skips, merges, and shifts (`min(req, T - horizon - 1)`).
   - Check every F1–F8 scenario for completeness, status==0, conservation<=1e-6, reconciliation<=1e-8, actual horizons, F1–F3 liquidations, F4 trough & terminal loss vs actual `LB(h0)` and halt/re-arm behavior (including stale rows), F5 depeg amplification <=1pp (with pending USDC included) and separate zero-floor case, F6 cost doubling, F7 bootstrap, F8 2/4/8h delays, K=1/2 failures, and 16 eligible + 1 ineligible census dates against saved status notices.

6. **Economics, Capacity, Comparisons & Sensitivities (S5–S8 / E1, E3, E4, E6, E8)**
   - Recompute $2M full-window, overlap, and extension geometric net APY, cumulative return, max drawdown, 8-stream decomposition, partial/full calendar years, C16 regimes, and opening-row asymmetry vs 100% Aave floor.
   - Verify F7 1,000 paired bootstrap paths: status counts, liquidations, chronological OI, marginal p50/p5/p1 for strategy and floor, and separate paired-excess p5. Evaluate strict S5 pass condition independently.
   - Verify S6 ($500k, $2M, $5M) exposure, slippage, binding constraints (including ties and decision-level attribution vs aggregate proxy), and check no extrapolated breakpoint or current-capacity claim.
   - Verify S7 benchmarks (DTB3, sUSDe, sDAI, 50% stETH/50% zero) on exact matched timestamps, signed bps edges, units, and proxy caveats.
   - Verify S8 strictly limited to 30%, 40%, zero reserve yield, and doubled costs (F6 counted once).

7. **Clean Offline Rebuilds & Public Release Audit (S9 / E5, E6, E7, E8)**
   - Attempt two clean offline reproductions in separate directories using the pinned environment (or document exact capability limits if pinned environment/network is unavailable).
   - Audit `PUBLICATION.md`, `REPORT.md`, `CLAIMS.md`, `ASSUMPTIONS.md`, `DATA_APPENDIX.md`, `BUILD_RECORD.md` for factual accuracy, claim lineage, adverse outcome preservation, tone, and chronology.
   - Re-verify original submission files are unchanged after audit.
