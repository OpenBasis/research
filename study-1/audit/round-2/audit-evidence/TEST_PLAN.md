> **Redacted public copy · [Review record](../../README.md)**  
> OpenBasis used separate preparation and review roles within one process. The project owner oversaw the review. The original titles refer to internal technical checks. Neither verdict provides human certification or third-party assurance.  
> Read status statements and file references as of the original document. The original is retained privately.  
> Original SHA-256 `8c2148bf2252f847b0f7e1ce391d11fe978b71954dd94778c0bf0d57b963e2f3`  
> Publication edits · 1 workstation roots masked.

---

# Independent Pre-Inspection Test Plan and Expected Calculations

**Study:** OpenBasis Research · Study 1 · The Basis Trade Baseline  
**Review:** Round 2 Independent Technical Audit  
**Submitted commit under review:** `66b4549160b6936d081cb83fb66ef6dd1438596b`  
**Prior FAIL commit:** `6ed3d4eefb10ad9e82c64d017b078af82da971eb`  
**Authored prior to reading:** `audit/round-1/AUDIT_RESPONSE.md`, `audit/RESPONSE.md`, Round 2 diffs, executable code, and all revised tables/reports.

Derived solely from the sealed design (`DESIGN.md`), seal record (`SEAL.md`), director's mandate (`inputs/protocol/Study_1_Mandate.md`), implementation decisions (`inputs/protocol/DECISIONS.md`), pre-seal trace (`inputs/protocol/PRESEAL_TRACE.md`), seal log (`inputs/protocol/LOG_at_seal.md`), and registries (`inputs/registry/*`).

---

## 1. Chronology, Seal Integrity, and Package Verification

1. **Bundle and repository verification:** Verify SHA-256 of `study-1-round-2.bundle`, clone cleanly outside the project into a disposable directory (`[REDACTED-WORK]/independent-round-2`), verify `git fsck --full`, `git bundle verify`, commit chain from design-only root `71c2266731cc3696d8dbab57044604896e62cb3e` (`DESIGN.md` alone) -> input commit `6bcfbcd2ad8afbd4a0bf336248214266b613deb3` -> Round 1 FAIL `6ed3d4eefb10ad9e82c64d017b078af82da971eb` -> Round 2 `66b4549160b6936d081cb83fb66ef6dd1438596b`.
2. **Immutability checks:** Confirm zero diff on `DESIGN.md` from `71c2266731cc3696d8dbab57044604896e62cb3e` to `HEAD`, zero diff on `DESIGN.md`, `SEAL.md`, and `inputs/` from `6bcfbcd2ad8afbd4a0bf336248214266b613deb3` and `6ed3d4eefb10ad9e82c64d017b078af82da971eb` to `HEAD`. Confirm zero undeclared design amendments.
3. **Input inventory:** Verify all 659 files bound by `inputs/inputs.json` (exact byte count and SHA-256).
4. **Before/after integrity:** Record SHA-256 digests of all 871 pre-existing files in `review/round-2/` before inspection and re-verify identical digests after saving `AUDIT_RESPONSE.md` and `audit-evidence/`.

---

## 2. Expected Calculations Derived from Sealed Specifications

### 2.1 Clock, Calendar, and Vintage Comparison (S1)
- **Hourly UTC grid:**
  - Warm-up starts `2023-05-12` (note early 8-hour funding cadence through `2023-06-08T00:00Z`).
  - Study start label: `2023-06-23T00:00:00Z` (`1687478400`), paired with Coinbase candle starting `2023-06-22T23:00:00Z`.
  - V1 control split label: `2026-09-17T14:00:00Z` (`1789657200`), inclusive. Expected count: `(1789657200 - 1687478400)/3600 + 1 = 28,383` labels (`0..28382`).
  - Extension: `2026-09-17T15:00:00Z` (`1789660800`) through `2026-12-14T23:00:00Z` (`1797289200`), inclusive. Expected count: `2,121` labels (`28383..30503`).
  - Full study total: `T = 30,504` labels (`(1797289200 - 1687478400)/3600 + 1 = 30,504`).
- **D1 & D2 checks:**
  - Verify exact presence of all 4 endpoint records (ETH/BTC funding floored to `2026-12-14T23:00Z`; ETH/BTC Coinbase candle starting `2026-12-14T22:00Z`), zero conflicting duplicates, exact missing-hour inventory (expect 3 shared missing funding hours per asset, 0 missing Coinbase hours in refreshed vs 10 missing per asset in V1 control).
  - Verify payment timestamp jitter distribution and Study 0 one-hour offset reconciliation.
  - Reconstruct perp price `perp_hat[t] = spot[t] * (1 + prem[t])` with carry-forward on missing components and zero cash flow on missing funding.
- **D3 & D4 proxy validation:**
  - Validate `perp_hat[t]` against Hyperliquid hourly candle close at `start = t - 1h` (so candle close is at `t`) on joint fresh overlap (count, RMSE, worst abs rel error).
  - Validate arithmetic mean of complete UTC days (24 fresh hourly `perp_hat` labels? Check exact alignment convention in code vs DESIGN: "arithmetic mean of complete UTC days of hourly proxy marks to the same date's reported daily mid. Align bucket starts to the previous hour. Exclude partial or stale days and report counts, RMSE and worst absolute relative error").
- **D4 & D5 lag and staleness:**
  - Latest daily observation with date `<= utc_date(t) - 1 day` (i.e. `ts <= t - 24h`).
  - Both end `2026-04-03` (`1,009` depth dates with 17 internal missing dates; `1,026` OI dates from `2023-06-13`).
  - V1 stale flag: `t > last_date_midnight + 48h` => starts `2026-04-05T01:00Z`.
  - Expected scheduled hours per asset (identical ETH/BTC):
    - Full window (`30,504`): V1 flag = `6,095`, prior-day OI missing = `6,096`, prior-day depth missing = `6,504` (`6,096 + 17*24`).
    - Control window (`28,383`): V1 flag = `3,974`, prior-day OI missing = `3,975`, prior-day depth missing = `4,383`.
    - Extension (`2,121`): all `2,121` hours stale/missing.
- **D6, D7, D9 DefiLlama rates:**
  - Strictly prior observation `tau < t`, generic `apy`, compounded hourly rate `r_h = (1 + apy/100)^(1/8760) - 1`.
  - D6 cutover: USDC.e until first hour strictly after first non-null native USDC timestamp (`2023-06-28T23:00:59.543Z` => `2023-06-29T00:00Z`).
  - Independently check `apyBase`, `apyReward`, `apy`, `tvlUsd` (liquidity/capacity vs modeled reserve balance/redemptions), observation age, and comparison vs Study 0 simple-APR `apyBase` with 24h cap.
- **D8 FRED DTB3:**
  - Skip non-observations (`.`), `D+1` availability lag, discount fraction `d = DTB3 / 100`, 91-day holding-period growth `g_91 = 91*d / (360 - 91*d)`, hourly effective rate `(1 + g_91)^(1/(91*24)) - 1`.
- **D10 Route lineage:**
  - Independently replay October 15, 2026 raw logs, blocks, and Hyperliquid ledger responses (`first_block` at/before midnight through `+3000`, first 25 qualifying USDC transfers to Bridge2, same sender deposit within `$0.01`, lag `>= -60s`, nearest abs diff; plus 61 consecutive block timestamps -> 60 gaps). Combine with 176 inherited matches and 14 gap windows (`14*60 + 60 = 900` gaps? Verify exact inherited count).
- **D11 Venue docs/metadata:** Verify dated snapshots exist and no historical terms are inferred beyond snapshot dates.

### 2.2 Mechanics, Accounting, and Independent Ledger Revaluation (S2)
- **Initial state:** `$2,000,000` in reserve (`NAV_0_pre = $2,000,000`). Hour `t = 0` executes initial allocation and pays trading/route costs, skipping accruals and mark changes. Accrual starts at `t = 1`.
- **Independent revaluation formula (no reliance on builder's accounting module):**
  At every recorded hour `t`, compute directly from physical balances and marks:
  - `spot_e_usd = spot_e_units * spot_e_mark`
  - `spot_b_usd = spot_b_units * spot_b_mark`
  - `short_e_notional = short_e_units * perp_e_mark` (and verify mark-to-market PnL flow into `venue_eq`)
  - `short_b_notional = short_b_units * perp_b_mark`
  - `NAV_indep = spot_e_usd + spot_b_usd + (venue_eq + reserve + pending_in + pending_out) * q_usdc` (verify sign/units of `venue_eq`, `reserve`, `pending` during both normal `q=1` and depeg `q < 1`!)
  - Verify `max |NAV_indep - NAV_recorded| <= $1e-8` across every recorded run, and `<= $1e-6` principal conservation error in stress scenarios.
- **Exact policy rules to audit line-by-line and recompute independently:**
  - Event order inside hour `t`: marks & stale check -> funding credit (`prev_short_units * curr_spot * signed_rate`), stETH unit growth (`prev_spot_e_units * r_steth` valued at prior spot, then spot price move on post-growth units -> carefully inspect decomposition and exposure!), Aave reserve accrual on prior reserve, perp MTM -> outage transitions -> due credits -> maintenance margin check (2%, 1% penalty + fees + slippage) -> fresh-state gate -> re-arm counter (168 fresh obs, paused on stale) -> HWM & 8% drawdown halt -> rebalance plan (45% target, 40–50% band, 40–60% split band, 1% OI cap, $100k/asset/hr normal clip) -> margin sizing (`r = 0.2945 + 1.5*0.02*(1+0.2945) = 0.333335`, 15% posted cap, 1% pad, 2% excess withdrawal, 95% held-req shortfall trim toward `eff_eq/(r+0.005)`) -> execution (decreases before increases, ETH then BTC, 4.5 bp perp, 10 bp spot, interpolated/extrapolated slippage, $1.50 route gas) -> C5 loss-bound loop (`venue_eq*q + |spot_e_usd - short_e_usd| + |spot_b_usd - short_b_usd| + 0.5*S <= 0.40*NAV`, fresh-state check to `$0.01`, separate stale reporting).
  - Verify stETH staking unit accumulation vs hedge units, mismatch tracking, spot/perp price components, trading sequences, costs, and halt triggers.
  - Truncation invariance test: run engine on truncated panel (including V1 split `28,383`) and confirm bitwise-identical states on prefix.
  - Control vs refreshed prefix test: compare isolated V1 control rebuild against refreshed prefix hour-by-hour and verify exact cause of first divergence (e.g., recovered Coinbase candles or revised raw inputs).
  - Registry enforcement test: verify delisted exclusion and missing stale-carry treatment refusal on the actual loader.

### 2.3 Transfers and Route Evidence (S3)
- Recompute empirical quantiles (`p50`, `p95`, `p99`) of:
  1. Block-gap inclusion proxy (all windows),
  2. Assumed 5s submission per tx (2 legs = 10s total),
  3. Directly measured block-to-credit lag (176 inherited + 6 October = 182 matches),
  4. Composed end-to-end time via discrete convolution (under independence) and quantile-sum dependence upper bound.
- Verify normal (0h) vs stressed (2h) routes, delay sweep (2h/4h/8h), failed landings (`K=1, 2`), 4-slot queue overflow refunds, gas accounting, and reserve reuse.
- Independently inspect raw notice files (`F8_ARB_Q3.html`, `F8_ARB_Q4.html`, `ARB1_Nov18.html`, `F8_HL_maintenance.json`, `F8_HL_incidents.json`, inherited postmortems) to verify every event's exact UTC time, classification, exclusion rationale, floored anchor index, eligibility (`25 <= h <= T-200`), and resulting claims.

### 2.4 Stress Battery (S4: F1–F8)
- Reconstruct anchors independently (`headroom / S`, `S > 0`, `24 < h < T-194`, median + 3 lows `>168h` apart; historical 1h/4h/24h extreme directions on start-normalized basket; `max(1, start-1)`, dedup, `min(req, T-horizon-1)`).
- Verify F1–F3 (both routes, 168h inclusive of event, zero liquidations), F4 (30d/90d × 0%/50% recovery + 7d, permanent to end; freeze after first outage hour's funding & mark; compare trough and terminal loss to actual anchor bound; verify halts and re-arms), F5 (separate 2%, 5% depegs and zero-floor for 30d+7d; check units during depeg; verify amplification `<= 1 pp` including transit), F6 (doubled costs once), F7 (1,000 circular 168h block paths, `PCG64` children spawned from `20230623`, chronological OI, check all statuses and revalue ledgers), F8 (delay sweep, failure sweep, 16 eligible + 1 ineligible census events).

### 2.5 Economics, Capacity, Comparisons, and Sensitivities (S5–S8)
- **S5 Economics ($2M):**
  - Geometric net APY: `(NAV_end / NAV_start)^(8760 / T) - 1`.
  - Cumulative return: `NAV_end / NAV_start - 1`.
  - Extension cumulative return: `NAV_end / NAV_split - 1` (continuous book, no reset).
  - Peak-to-trough max drawdown from hourly NAV path.
  - Full dollar decomposition summing exactly to `NAV_end - NAV_start` and arithmetic annualized rates on mean NAV.
  - Calendar year table (with partial years 2023 and 2026 explicitly labeled) and regime breakdown (720h basket return ±15% strict thresholds, expanding-to-168h funding sign).
  - First-row asymmetry quantification (row-0 strategy entry cost & zero accrual vs row-0 Aave floor accrual).
  - Bootstrap (`N = 1000`, NumPy linear interpolation): marginal `p50`, `p5`, `p1` for strategy and 100% Aave, AND separate `p5` of paired differences (`strat_i - aave_i`).
  - Economic gate: strictly beat 100% Aave on full-window APY AND on marginal bootstrap `p5`. Note that a faithfully measured economic miss fails S5 independently of calculation correctness!
- **S6 Capacity:** Run `$0.5M`, `$2M`, `$5M`; independently tally hourly binding constraints (OI cap, $100k clip, posted cap, reserve/spot affordability, ties), achieved exposure, slippage, and verify no unsupported breakpoint inference.
- **S7 Comparisons:** Match exact valid-hour intersections for T-bill (DTB3), sUSDe, sDAI, and 50% stETH / 50% zero-yield composite. Independently verify signed differences in basis points (strategy minus benchmark and/or clearly labeled sign convention) and check units & proxy disclosures.
- **S8 Sensitivities:** Verify exact 4 variants (30% short, 40% short, zero reserve yield, F6 doubled costs counted once) with no extra policy search.

### 2.6 Reproduction, Record, and Prior Findings (S9 & Round 1 Closure)
- Inspect all executable scripts and engine code before running anything.
- Verify pinned environment (`Python 3.13.15` arm64, 20 locked packages, single-thread settings).
- Execute two clean cold offline rebuilds in separate disposable directories following `README.md` with `--compare` and verify exact SHA-256 matches against `result_hashes.json`.
- Audit every claim in generated reports, README replication instructions, source-to-claim links, and audit artifacts.
- Independently retest and assign separate dispositions to `R1-M01`, `R1-M02`, `R1-M03`, `R1-N01`, `R1-N02`, `R1-N03`, and `R1-N04`, challenging both Round 1 review and Round 2 reply where evidence warrants, and record any newly discovered findings.
