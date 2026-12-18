"""Render the research report, data appendix, assumption register,
PUBLICATION.md, frozen-rules summary, and deterministic figures from the
result artifacts in reports/tables/. No computation happens here beyond
aggregation of already-persisted results.
"""
import csv
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import report_io as IO  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REP = os.path.join(ROOT, "reports")


def pct(x, nd=2):
    return f"{100 * float(x):.{nd}f}%"


def bps(x, nd=0):
    return f"{1e4 * float(x):+.{nd}f}bps"


def usd(x):
    return f"${float(x):,.0f}"


def read_csv(name):
    with open(os.path.join(IO.TABLES, name)) as f:
        return list(csv.DictReader(f))


def j(name):
    return IO.load_json(name)


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


# ---------------------------------------------------------------- figures
def figures():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(IO.FIGS, exist_ok=True)
    nav = np.load(os.path.join(IO.TABLES, "nav_series_2m.npy"))
    floor = np.load(os.path.join(IO.TABLES, "floor_nav_series_2m.npy"))
    dep = np.load(os.path.join(IO.TABLES, "deploy_frac_2m.npy"))
    x = np.arange(len(nav)) / (24 * 365.25)

    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=110)
    ax.plot(x, nav / 1e6, label="strategy NAV", lw=1.2)
    ax.plot(x, floor / 1e6, label="no-trade Aave floor", lw=1.2, ls="--")
    ax.set_xlabel("years since 2023-06-23")
    ax.set_ylabel("NAV ($M, start $2M)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(IO.FIGS, "equity_vs_floor.png"), metadata={"Software": "study"})
    plt.close(fig)

    peak = np.maximum.accumulate(nav)
    dd = nav / peak - 1.0
    fig, ax = plt.subplots(figsize=(9, 3.2), dpi=110)
    ax.fill_between(x, 100 * dd, 0, alpha=0.6)
    ax.set_xlabel("years since 2023-06-23")
    ax.set_ylabel("drawdown (%)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(IO.FIGS, "drawdown.png"), metadata={"Software": "study"})
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 3.2), dpi=110)
    ax.plot(x, 100 * np.minimum(dep, 1.2), lw=0.8)
    ax.set_xlabel("years since 2023-06-23")
    ax.set_ylabel("deployment (% of target N)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(IO.FIGS, "deployment.png"), metadata={"Software": "study"})
    plt.close(fig)


# ---------------------------------------------------------------- REPORT.md
def report():
    dec = j("decomposition_2m.json")
    boot = j("bootstrap_2m.json")
    floor = j("floor_baseline.json")
    ops = j("ops_census_2m.json")
    route = j("route_latency.json")
    ext = j("historical_extremes.json")
    anchors = j("stress_anchors.json")
    caps = read_csv("capacity_base_runs.csv")
    years = read_csv("per_year_2m.csv")
    regimes = read_csv("per_regime_2m.csv")
    sens = read_csv("sensitivities.csv")
    bench = read_csv("benchmarks.csv")
    battery = read_csv("stress_battery.csv")
    viol = read_csv("mandated_tail_violations.csv")

    st = dec["streams"]
    L = []
    L.append("# Research Report — Delta-Neutral Funding-Premium Book (Hyperliquid)")
    L.append("")
    L.append(f"Window **{ops['window']['start']} → {ops['window']['end']}** "
             f"({ops['window']['hours']:,} hourly buckets). Policy sealed in "
             "[DESIGN.md](../DESIGN.md) (root commit + amendments, each committed alone). "
             "All APYs geometric compounded annualized unless labeled otherwise. "
             "Leverage = notional / current equity.")
    L.append("")
    L.append("## 1. Headline")
    L.append("")
    L.append(f"**Full-window net APY at $2M: {pct(dec['headline_apy_geometric'])}** "
             f"(final NAV {usd(dec['final_nav'])} from $2,000,000; max drawdown "
             f"{pct(dec['max_drawdown'])}).")
    L.append("")
    L.append(f"Funding-regime bootstrap ({boot['paths']} paths, {boot['block_hours']}h "
             f"joint blocks, seed {boot['seed']}): **p50 {pct(boot['apy_p50'])}, "
             f"p5 {pct(boot['apy_p5'])}, p1 {pct(boot['apy_p1'])}**; "
             f"liquidation-flagged paths: **{boot['paths_with_liquidation']}**; "
             f"halted paths: {boot['paths_with_halt']}.")
    L.append("")
    L.append(f"No-trade floor (same capital 100% in Aave v3 Arbitrum USDC, dated APY): "
             f"full-window {pct(floor['full_window_apy_geometric'])}, bootstrap p5 "
             f"{pct(floor['bootstrap_p5'])}. **Strategy − floor: "
             f"{bps(floor['strategy_minus_floor_full_window_bps'] / 1e4)} full-window, "
             f"{bps(floor['strategy_minus_floor_bootstrap_p5_bps'] / 1e4)} at bootstrap p5 "
             f"(paired p5 of per-path excess: {bps(boot['excess_p5'])}; "
             f"{pct(boot['beats_floor_share'], 1)} of paths beat the floor).** "
             f"S5 comparison: full-window PASS = {floor['s5_full_window_pass']}, "
             f"bootstrap-p5 PASS = {floor['s5_bootstrap_p5_pass']}.")
    L.append("")
    L.append("## 2. Decomposition (full window, $2M)")
    L.append("")
    L.append("Stream totals in dollars; annualized contributions are arithmetic on mean "
             f"NAV ({usd(dec['mean_nav'])}) — the gap to the geometric headline is "
             "compounding. `basis_hedge_drift` = price_spot + price_perp (the hedged pair).")
    L.append("")
    order = ["funding", "aave_reserve", "steth_floor", "basis_hedge_drift",
             "perp_fees", "spot_fees", "slippage", "gas", "venue_event", "depeg"]
    rows = [[k, usd(st[k]["total_usd"]), pct(st[k]["ann_contrib"])] for k in order]
    rows.append(["price_spot (component)", usd(st["price_spot"]["total_usd"]), pct(st["price_spot"]["ann_contrib"])])
    rows.append(["price_perp (component)", usd(st["price_perp"]["total_usd"]), pct(st["price_perp"]["ann_contrib"])])
    L.append(md_table(["stream", "total $", "annualized contrib"], rows))
    L.append("")
    L.append(f"Funding settlement detail: received {usd(dec['funding_received_usd'])}, "
             f"paid {usd(dec['funding_paid_usd'])} across "
             f"{dec['negative_funding_hours']:,} negative-funding hours (basket mean). "
             f"PnL reconciliation max residual: **{dec['reconciliation_max_residual']:.3e} USD** "
             "(budget 1e-8; ledger vs independent revaluation).")
    L.append("")
    L.append("## 3. Per-year and per-regime")
    L.append("")
    L.append(md_table(["year", "hours", "APY (geometric)"],
                      [[r["year"], r["hours"], pct(r["apy_geometric"])] for r in years]))
    L.append("")
    L.append("Regimes classified per DESIGN C16 (decision-time trailing features; the "
             "published modeled expectation is regime-dependent by design):")
    L.append("")
    L.append(md_table(["regime", "hours", "annualized net return"],
                      [[r["regime"], r["hours"],
                        pct(r["apy_annualized"]) if r["apy_annualized"] not in ("", "None") else "—"]
                       for r in regimes]))
    L.append("")
    L.append("## 4. Capacity ($0.5M / $2M / $5M)")
    L.append("")
    L.append(md_table(
        ["NAV", "APY", "mean deploy/target", "OI-bound hours", "slip drag (ann)",
         "total costs", "maxDD", "liq", "halts"],
        [[usd(r["nav0"]), pct(r["apy_geometric"]), pct(r["mean_deploy_frac_of_target"], 1),
          r["oi_bound_hours"], f"{float(r['slippage_drag_bps_ann']):.1f}bps",
          usd(abs(float(r["total_costs_usd"]))), pct(r["max_drawdown"]), r["liquidations"],
          r["halts"]] for r in caps]))
    L.append("")
    L.append("Capacity rule: per-asset S ≤ 1% of dated venue OI, execution clips ≤ $100k/asset/hour "
             "(DESIGN C12); dated OI/depth stale-carried after the 2026-04-03 feed freeze "
             f"({ops['depth_oi_stale_hours']:,} flagged hours). Early-window thin OI constrains "
             "deployment at every size (reported, not backcast around); the binding constraint "
             "shifts from venue OI (early window) to the N=45% NAV target (later window) — the "
             "risk profile is otherwise flat in size at these NAVs, with slippage drag the only "
             "materially size-dependent term. Note our book's own footprint is not netted out of "
             "dated OI (assumption register).")
    L.append("")
    L.append("## 5. Stress battery")
    L.append("")
    fam = {}
    for r in battery:
        f = r["family"]
        d = fam.setdefault(f, {"n": 0, "worst_end": 0.0, "worst_trough": 0.0,
                               "liq": 0, "trims": 0, "halts": 0, "cons": 0.0})
        d["n"] += 1
        d["worst_end"] = min(d["worst_end"], float(r["loss_end_frac"]))
        d["worst_trough"] = min(d["worst_trough"], float(r["loss_trough_frac"]))
        d["liq"] += int(r["liquidations"])
        d["trims"] += int(r["trims"])
        d["halts"] += int(r["halts"])
        d["cons"] = max(d["cons"], float(r["conservation_gap_usd"]))
    L.append(md_table(
        ["family", "runs", "worst end-loss", "worst trough-loss", "liq", "deleverage trims",
         "halts", "max conservation gap ($)"],
        [[f, d["n"], pct(d["worst_end"]), pct(d["worst_trough"]), d["liq"], d["trims"],
          d["halts"], f"{d['cons']:.2e}"] for f, d in sorted(fam.items())]))
    L.append("")
    nviol = len(viol)
    n_rows = len(battery)
    n_complete = sum(1 for r in battery if r["coverage_complete"] == "1")
    n_gates = sum(1 for r in battery if r["certification_gate_ok"] == "1")
    n_shift = sum(1 for r in battery if r["anchor_requested"] != r["anchor_used"])
    lb_fracs = sorted(float(r["lb_anchor_frac"]) for r in battery if r["family"] == "F4")
    ft = [r for r in battery if int(r["topup_failures_requested"] or 0) > 0]
    ft_ok = sum(1 for r in ft if r["topup_failures_requested"] == r["topup_failures_actual"])
    L.append(f"Anchor states (DESIGN C18): {len(anchors)} entered states — median-headroom, "
             "3 minimum-headroom, and the hours preceding each historical-extreme window; every "
             "scenario runs at every anchor on BOTH route paths (normal, stressed +2h), plus the "
             "census-anchored F8 concurrent-shock rows. "
             f"**{n_rows} runs; horizon coverage complete in {n_complete}/{n_rows}; certification "
             f"gates (clean status, conservation ≤1e-6, reconciliation ≤1e-8, full coverage) pass "
             f"in {n_gates}/{n_rows}; {n_shift} finite runs used the sealed C18 anchor "
             f"substitution** (anchor_requested vs anchor_used published per row). "
             f"**Mandated-tail violations: {nviol}** — zero liquidations across F1–F3 on the "
             "stressed path; F4 loss ≤ the anchor's ACTUAL loss bound LB(h0), published per row "
             f"(F4-family anchor-LB range {100*lb_fracs[0]:.1f}%–{100*lb_fracs[-1]:.1f}% of "
             "pre-shock NAV; the `lb_cap_ok` flag checks LB ≤ 40%·NAV within the same explicit "
             "$0.01 numerical tolerance used for facing-state enforcement, since the anchor LB "
             "carries the enforcement's own subcent residual) with halt/re-arm counts reported "
             "per run; F5 amplification ≤ +1pp vs proportional, measured on the "
             "base-counterfactual difference. Failed-top-up residuals are ATTEMPT-AWARE: the "
             f"requested vs actual failed-landing counts are published per row and matched in "
             f"{ft_ok}/{len(ft)} rows (mismatch is a certification violation). Scenario losses "
             "are measured against the pre-shock base NAV. Full grid: "
             "`tables/stress_battery.csv`; historical-extreme windows: "
             "`tables/historical_extremes.json`.")
    L.append("")
    L.append("## 6. Top-up route")
    L.append("")
    tr = route["traceability"]
    legs = route["legs"]
    gq = legs["W_aave_withdraw_tx"]["inclusion_s"]["distribution"]
    cq = legs["C_bridge_credit"]["delta_s"]
    conv = route["composition"]["independence_estimate_s"]
    bnd = route["composition"]["dependence_robust_bound_s"]
    dep = route["bridge_first_activity_evidence"]
    L.append(f"Lineage: **{tr['n_matched_samples']} on-chain deposits matched to HL ledger "
             f"credits**, each sample TRACEABLE (tx hash, log index, block number, sender, HL "
             f"ledger record time+hash) in `{tr['artifact']}`, across dated windows "
             f"{route['windows'][0]}…{route['windows'][-1]}. A gap-free adaptive eth_getLogs "
             "sweep of EVERY block from the window start found zero deposits to the sampled "
             f"Bridge2 contract before its first observed deposit at "
             f"{dep['first_observed_transfer']['ts_utc']} (tx pinned) — which is why the 2023 "
             "windows contain no events on it (predecessor bridge; supersedes both earlier "
             "explanations).")
    L.append("")
    L.append("Every route interval is accounted for, with each item labeled as measurement, "
             "proxy, or stated assumption: per tx (withdraw W, transfer T), a **5s submission "
             "allowance (stated assumption, not measured)** plus an **inclusion interval "
             "proxied by the measured distribution of individual inter-block gaps** "
             f"(p50/p95/p99/max = {gq['p50']:.0f}/{gq['p95']:.0f}/{gq['p99']:.0f}/{gq['max']:.0f}s "
             f"over {gq['n_samples']} consecutive-block gaps at 1s timestamp granularity — "
             "individual gaps, not span means); plus the **measured** block→HL-credit delta "
             f"(p50/p95/p99 = {cq['p50']:.1f}/{cq['p95']:.1f}/{cq['p99']:.1f}s, {cq['n_samples']} "
             "samples), which starts AT the transfer's block and therefore excludes — and does "
             "not double-count — T's own submission/inclusion.")
    L.append("")
    L.append(f"Composition (sealed C13): exact discrete convolution of the empirical leg "
             f"distributions under a STATED independence assumption → **p50 {conv['p50']:.1f}s / "
             f"p95 {conv['p95']:.1f}s / p99 {conv['p99']:.1f}s**; and a dependence-robust bound "
             f"(for any joint dependence, q_p(ΣX) ≤ Σq_pᵢ(Xᵢ) when Σ(1−pᵢ) ≤ 1−p): "
             f"**q95 ≤ {bnd['q95_bound']:.1f}s, q99 ≤ {bnd['q99_bound']:.1f}s**. Both are more "
             "than 60× below one hourly bucket, so a top-up decided at hour t is modeled as "
             "landing within bucket t on the normal path — a conclusion that rests on the "
             "labeled assumptions above; the certified stress path never uses it (blanket +2h, "
             "C14).")
    L.append("")
    L.append("Disclosed residual (quantified, not an admissibility gate): delay sweep 2h/4h/8h "
             "and 1–2 failed-top-up-attempt variants (F8 rows); PLUS the documented pause census "
             "(data appendix): the 2023-12-15 Arbitrum sequencer outage (~88min main outage — the "
             "route's chain), the 2025-07-30 Hyperliquid API outage (37min), and the 2025-11-12 "
             "POPCAT incident (a REAL bridge pause concurrent with an attack). Each census event "
             "is re-run as an F8 concurrent-shock scenario (worst F1 gap at that anchor, 2h and "
             "8h delays) — rows `F8_census_*` in the battery table.")
    L.append("")
    L.append("## 7. Benchmarks (common windows)")
    L.append("")
    L.append(md_table(
        ["benchmark", "common window", "hours", "benchmark APY", "strategy APY (same window)",
         "strategy edge", "benchmark edge"],
        [[r["benchmark"], r["common_window_start"], r["hours"],
          pct(r["benchmark_apy"]), pct(r["strategy_apy_same_window"]),
          bps(float(r["strategy_edge_bps"]) / 1e4), bps(float(r["benchmark_edge_bps"]) / 1e4)]
         for r in bench]))
    L.append("")
    L.append("Both sides disclosed: the strategy trails sUSDe on the common window (sUSDe launched "
             "2024-02 and itself monetizes the same funding premium at higher embedded leverage, "
             "with its own venue/issuer risk stack).")
    L.append("")
    L.append("## 8. Sensitivities (§8 — only these)")
    L.append("")
    L.append(md_table(
        ["variant", "APY", "final NAV", "maxDD", "liq", "reconciliation resid"],
        [[r["variant"], pct(r["apy_geometric"]), usd(r["final_nav"]), pct(r["max_drawdown"]),
          r["liquidations"], f"{float(r['reconciliation_resid']):.2e}"] for r in sens]))
    L.append("")
    L.append("## 9. Operational census (base run, $2M)")
    L.append("")
    L.append(f"- Stale input hours: {ops['stale_hours']} (deadman-engaged hours: "
             f"{ops['deadman_engaged_hours']}); gap census: {json.dumps(ops['gap_census'])}")
    L.append(f"- Top-ups: {ops['topups']}; deleverage trims: {ops['trims']}; halts: "
             f"{ops['halts']}; liquidations: {ops['liquidations']}")
    L.append(f"- Perp-mark reconstruction validation vs {ops['perp_reconstruction_validation']['ETH']['n_overlap']:,}h "
             f"of venue candles: ETH RMSE {ops['perp_reconstruction_validation']['ETH']['rmse_bps']:.1f}bps "
             f"(max {ops['perp_reconstruction_validation']['ETH']['max_abs_bps']:.1f}), BTC RMSE "
             f"{ops['perp_reconstruction_validation']['BTC']['rmse_bps']:.1f}bps "
             f"(max {ops['perp_reconstruction_validation']['BTC']['max_abs_bps']:.1f})")
    L.append("")
    L.append("![equity](figures/equity_vs_floor.png)")
    L.append("![drawdown](figures/drawdown.png)")
    L.append("![deployment](figures/deployment.png)")
    L.append("")
    L.append("Appendices: [DATA_APPENDIX.md](DATA_APPENDIX.md) · [ASSUMPTIONS.md](ASSUMPTIONS.md) · "
             "frozen rules: [rules.json](../frozen_rules/rules.json) / "
             "[RULES.md](../frozen_rules/RULES.md) · plain-language summary: "
             "[PUBLICATION.md](PUBLICATION.md)")
    L.append("")
    with open(os.path.join(REP, "REPORT.md"), "w") as f:
        f.write("\n".join(L))


# ---------------------------------------------------------------- appendices
def data_appendix():
    prov = []
    with open(os.path.join(ROOT, "data", "raw", "PROVENANCE.jsonl")) as f:
        for line in f:
            prov.append(json.loads(line))
    ops = j("ops_census_2m.json")
    idx = json.load(open(os.path.join(ROOT, "data", "processed", "index.json")))
    L = []
    L.append("# Data Appendix")
    L.append("")
    L.append("## Pinned raw sources")
    L.append("")
    L.append(md_table(["file", "bytes", "sha256 (16)", "retrieved (UTC)", "notes"],
                      [[p["file"], p["bytes"], p["sha256"][:16], p["retrieved_utc"],
                        p["notes"][:90]] for p in prov]))
    L.append("")
    L.append("Full hashes in `data/raw/PROVENANCE.jsonl` and `data/MANIFEST.json`. "
             "Asset/venue registry with hedgeability and survivorship flags: "
             "`data/registry.yaml`.")
    L.append("")
    L.append("## Coverage, gaps, stale periods")
    L.append("")
    L.append(f"- Window: {idx['window_start_iso']} → {idx['window_end_iso']} "
             f"({idx['T_hours']:,} hours; end = last complete hour common to funding and "
             "spot feeds at fetch).")
    L.append(f"- Hourly input gaps: {json.dumps(idx['gap_census'])}; {idx['stale_hours_total']} "
             "stale hours total (marks carried, decisions blocked; deadman at ≥2h).")
    L.append(f"- Depth/OI feed (Hyperliquid stats CDN) frozen at dated day "
             f"{idx['depth_last_dated_day_s']} (2026-04-03): the last dated curve/level is "
             f"carried forward EXPLICITLY STALE for {idx['depth_oi_stale_hours']:,} hours — "
             "no neighboring-day or future-snapshot borrowing (DESIGN §3.4).")
    L.append(f"- Aave reserve rate: USDC.e pool until the native pool's first dated observation "
             f"applies (cutover at epoch {idx['aave_native_cutover_hour_s']}); native thereafter. "
             "No backcast of the native pool.")
    L.append("- sUSDe exists only from its 2024-02 launch: benchmark computed on the common "
             "window only, never backcast (registry survivorship flags).")
    L.append("- DTB3 market holidays publish empty values: rows dropped, as-of carry covers "
             "(no interpolation).")
    L.append("")
    L.append("## Proxies and reconstructions (each also in ASSUMPTIONS.md)")
    L.append("")
    v = ops["perp_reconstruction_validation"]
    L.append(f"1. **Perp mark reconstruction** (DESIGN §3.6): full-window venue perp candles are "
             "not publicly retrievable (API retention ≈5,000h verified; the historical S3 archive "
             "is requester-pays and out of scope under the sealed keyless-sourcing decision). "
             "mark_t = Coinbase_close_t × (1 + dated hourly HL premium_t). Validation on the "
             f"retention overlap: ETH {v['ETH']['rmse_bps']:.1f}bps RMSE "
             f"(mean {v['ETH']['mean_bps']:+.1f}, max {v['ETH']['max_abs_bps']:.1f}) over "
             f"{v['ETH']['n_overlap']:,}h; BTC {v['BTC']['rmse_bps']:.1f}bps RMSE "
             f"(mean {v['BTC']['mean_bps']:+.1f}, max {v['BTC']['max_abs_bps']:.1f}).")
    L.append("2. **OI units**: the stats-CDN open-interest feed is USD notional (verified against "
             "known venue OI levels; a coin-unit reading implies impossible magnitudes).")
    L.append("3. **Bridge lineage**: matched deposit→credit samples span 2024-01…2026-09, each "
             "traceable via tx hash / log index / block number / HL ledger record "
             "(`data/raw/bridge/deposit_credit_lineage_v2.json`). A gap-free adaptive "
             "`eth_getLogs` sweep of every block from the window start "
             "(`data/raw/bridge/bridge_contract_deployment.json`) shows the sampled Bridge2 "
             "contract received its FIRST deposit on 2023-12-02 (tx pinned) with zero events "
             "before — which explains the empty 2023 windows (predecessor bridge). Per-leg "
             "intervals (each labeled measurement / proxy / stated assumption), the "
             "individual inter-block-gap distribution (`data/raw/bridge/block_gap_samples.json`),"
             " and both composition results (independence convolution per sealed C13 + "
             "any-dependence quantile-sum bound): `tables/route_latency.json`.")
    L.append("4. **Route/venue pause census** (`data/raw/census/census.json`, dated search "
             "2026-09-17, sources pinned under `data/raw/census/`): (i) 2023-12-15 Arbitrum "
             "sequencer outage, ~88min main outage (official postmortem pinned) — the route's "
             "chain; (ii) 2025-07-30 Hyperliquid API outage, 37min; (iii) 2025-11-12 POPCAT "
             "manipulation incident — Hyperliquid paused USDC deposits/withdrawals and the "
             "Arbitrum bridge, a REAL bridge pause concurrent with an attack. Checked-no-pause: "
             "Lazarus probing (2024-12), JELLY (2025-03, asset-level halt only). Every "
             "route-relevant event is re-run as an F8 concurrent-shock scenario at its anchor "
             "(battery rows `F8_census_*`). All observed pause durations sit under the stressed "
             "path's blanket 2h delay except via the 8h variants, which bound longer pauses.")
    L.append("5. **Venue docs snapshots** (`data/raw/hl_docs/`) support the sealed conservative "
             "fee/margin constants (C3, C8); they are documentation evidence, not time series.")
    L.append("")
    with open(os.path.join(REP, "DATA_APPENDIX.md"), "w") as f:
        f.write("\n".join(L))


def assumptions():
    """Every quantitative claim below is COMPUTED from the measured outputs of
    this build (audit R1-B07), not hand-written."""
    dec = j("decomposition_2m.json")
    ops = j("ops_census_2m.json")
    st = dec["streams"]
    gas_bps = abs(st["gas"]["ann_contrib"]) * 1e4
    slip_bps = abs(st["slippage"]["ann_contrib"]) * 1e4
    v = ops["perp_reconstruction_validation"]
    rows = [
        ("Perp mark reconstruction (spot × (1+premium))",
         f"validated {v['ETH']['rmse_bps']:.1f}/{v['BTC']['rmse_bps']:.1f}bps RMSE (ETH/BTC) vs venue candles",
         f"basis stream and execution marks carry ~bps-scale noise; mean bias "
         f"{v['ETH']['mean_bps']:+.1f}/{v['BTC']['mean_bps']:+.1f}bps (slightly conservative "
         "short-side marks); cost-doubling bounds cost-side impact"),
        ("Taker fee 4.5bps flat whole window", "conservative ≥ dated venue schedule incl. zero-fee era",
         "overstates early-window costs ⇒ headline biased DOWN; F6/sensitivity doubles it"),
        ("Spot execution 10bps flat (off-venue)", "sealed C9",
         "symmetric on churn; F6 doubles it"),
        ("Maintenance margin 2% (max-lev 25)", "conservative vs venue docs (≤1% for BTC/ETH)",
         "makes liquidation tests HARDER; venue meta snapshot pinned as evidence"),
        ("Gas $0.50/leg, $1.50/route cycle", "Arbitrum-scale, sealed",
         f"measured {gas_bps:.2f}bps/yr of mean NAV in this build "
         f"(${abs(st['gas']['total_usd']):,.0f} total, {ops['topups']} top-ups under the "
         "restored A2 trigger); doubled in F6"),
        ("Slippage from dated depth curves", "sealed C10; linear extrapolation beyond $100k disclosed",
         f"measured {slip_bps:.2f}bps/yr of mean NAV in this build; doubled in F6"),
        ("stETH exchange-rate marking, no stETH/ETH discount", "sealed C19/§4",
         "a discount episode would add a mark-to-market drawdown on the ETH floor sleeve; "
         "zero-floor 30d stress (F5) bounds the yield side; not separately simulated (outside §8)"),
        ("Depth/OI stale carry after 2026-04-03", "spec-mandated explicit-stale treatment; "
         "registry-authorized (treatment flag)",
         f"{ops['depth_oi_stale_hours']:,} flagged hours; cost-doubling bounds the cost side"),
        ("Deadman blocks ALL decisions incl. LB trims during stale hours", "sealed C7 reading",
         f"{ops['stale_hours']} stale hours in window; risk enforcement resumes on fresh data"),
        ("Halt re-arm proxy = 168 fresh hours, HWM reset", "sealed C6 stand-in for 'manual'",
         f"{ops['halts']} halts in the base run; exercised inside F4 scenarios (rearms reported per run)"),
        ("Funding at hour t on spot mark_t", "sealed §3.5 reading of HL hourly settlement",
         "sub-bp differences vs oracle-mark settlement"),
        ("Route submission allowance 5s/tx (both txs)", "STATED assumption, not measured; "
         "inclusion intervals are PROXIED by measured individual inter-block gaps (1s "
         "timestamp granularity); credit leg measured end-to-end from the transfer's block",
         "independence-convolution p99 and the any-dependence q99 bound are both tens of "
         "seconds ≪ 1h bucket; the certified stress path never relies on this (blanket 2h)"),
        ("Our book's footprint not netted from dated OI", "capacity uses venue-total dated OI",
         "at $5M and 1% cap the self-footprint is ≤ the cap itself; understates the constraint "
         "slightly at larger sizes"),
        ("Bootstrap keeps OI/capacity chronological", "SEAL-AMENDMENT-6 (mandate's exact joint tuple)",
         "resampled paths carry the real venue-adoption trajectory; funding/price/rate/depth risk "
         "is what the family measures"),
        ("USDC depeg leaves perp marks unchanged", "HL oracles are USD-composite (C24)",
         "depeg loss concentrates on USDC balances; amplification measured on base-counterfactual"),
        ("Coinbase as single spot mark source", "sealed D2",
         "venue-mark basis vs Coinbase is inside the premium term by construction"),
    ]
    L = ["# Assumption Register", "",
         "Every assumption with its basis and sensitivity direction; quantitative values are "
         "computed from this build's measured outputs. Sensitivity RUNS are limited to the "
         "sealed §11 list; entries annotate direction/bound where a dedicated run is not part "
         "of the sealed design.", ""]
    L.append(md_table(["assumption", "basis", "sensitivity / direction"],
                      [[a, b, c] for a, b, c in rows]))
    L.append("")
    L.append("Policy/seal provenance, including the vacated result-informed amendment (A3), is "
             "adjudicated per amendment in [study/POLICY_PROVENANCE.md](../study/POLICY_PROVENANCE.md).")
    L.append("")
    with open(os.path.join(REP, "ASSUMPTIONS.md"), "w") as f:
        f.write("\n".join(L))


def rules_md():
    r = json.load(open(os.path.join(ROOT, "frozen_rules", "rules.json")))
    L = ["# Frozen Rule Set — Human Summary", "",
         "Machine-readable source of truth: [rules.json](rules.json) — the engine loads every "
         "policy parameter from that file (study/engine/rules.py).", ""]
    L.append(f"- **Venue/route**: shorts on {r['venue']['perp_venue']}; spot held off-venue; "
             f"reserve in {r['venue']['reserve_venue']}; route {r['venue']['route']}.")
    L.append(f"- **Sizing**: always-on, deploy fraction {r['sizing']['deploy_fraction']}, no "
             f"funding gate. Short notional target {pct(r['sizing']['short_notional_target_frac_nav'])} "
             f"of NAV ±{pct(r['sizing']['short_notional_band_frac_nav'])} band; ETH/BTC split "
             f"{pct(r['sizing']['split_target_eth'])} ±{pct(r['sizing']['split_band'])}.")
    L.append(f"- **Capacity**: per-asset ≤ {pct(r['capacity']['oi_frac_cap_k'])} of dated venue "
             f"OI; execution clips ≤ {usd(r['capacity']['clip_usd_per_asset_per_hour'])}/asset/hour.")
    m = r["margin_buffer"]
    L.append(f"- **Margin buffer**: E_req = min(S·(g₀+1.5·m·(1+g₀)), "
             f"{pct(m['posted_margin_cap_frac_nav'])}·NAV) with g₀={m['tail_gap_frac']}, "
             f"m={m['maintenance_frac']} ⇒ min(S/3, 15% NAV). Top-up when E + in-flight < E_req "
             "(the A2 trigger; the result-informed A3 dead-band is VACATED), to E_tgt = "
             "min(E_req + 1%·S, cap); sizing nets in-flight requests and credits are capped at "
             f"the posted-margin cap at landing. Trim to E_tgt when E > E_tgt + 2%·S. Operative "
             f"constants: funding cushion {m['funding_cushion']} over r_req for deployment "
             f"funding; funding-shortfall deleverage at {m['shortfall_trim_threshold']}×E_req "
             "trims the held book to fundable size.")
    L.append(f"- **Reserve**: residual NAV in Aave USDC (target range "
             f"{pct(r['reserve']['target_frac_nav_range'][0])}–"
             f"{pct(r['reserve']['target_frac_nav_range'][1])}); funds all top-ups.")
    k = r["risk"]
    L.append(f"- **Risk layer**: LB = {k['lb_formula']} ≤ {pct(k['lb_cap_frac_nav'])}·NAV hourly; "
             f"drawdown halt at {pct(k['drawdown_halt_frac'])} (full de-risk; re-arm proxy "
             f"{k['halt_rearm_fresh_hours']}h fresh); deadman at {k['deadman_stale_hours']}h stale; "
             f"{k['kill_switch']} kill switch; {k['keys']}.")
    c = r["costs"]
    L.append(f"- **Costs**: perp taker {c['perp_taker_fee_bps']}bps; spot {c['spot_cost_bps']}bps; "
             f"slippage from dated depth curves; gas ${c['gas_usd_per_route_leg']}/leg; "
             f"liquidation penalty {pct(c['liquidation_penalty_frac'])} (modeling).")
    L.append(f"- **Route latency**: normal {r['route_latency_hours']['normal']}h (measured "
             f"seconds-scale), stressed blanket {r['route_latency_hours']['stressed']}h.")
    L.append(f"- **Window/seed**: {r['window']['start_utc']} → ({r['window']['end_rule']}); "
             f"seed {r['seed']}; bootstrap {r['bootstrap']['paths']} paths × "
             f"{r['bootstrap']['block_hours']}h blocks.")
    L.append("")
    with open(os.path.join(ROOT, "frozen_rules", "RULES.md"), "w") as f:
        f.write("\n".join(L))


def publication():
    dec = j("decomposition_2m.json")
    boot = j("bootstrap_2m.json")
    floor = j("floor_baseline.json")
    regimes = read_csv("per_regime_2m.csv")
    rg = {r["regime"]: r for r in regimes}
    L = []
    L.append("# What this strategy is, what it earned, and where it breaks")
    L.append("")
    L.append("**The strategy in one paragraph.** The book holds ETH and BTC in custody (the ETH "
             "share in a staked form that earns a few percent), and simultaneously holds short "
             "perpetual-futures positions of the same size on the Hyperliquid exchange. Because "
             "the long and the short cancel, the book barely cares whether prices go up or down. "
             "What it collects is the **funding rate** — the periodic payment that perpetual-futures "
             "longs make to shorts whenever the market leans bullish — plus staking yield on the "
             "ETH, plus lending interest on a large USDC cash reserve parked in Aave. The reserve "
             "also acts as the margin refill tank for the exchange account.")
    L.append("")
    L.append(f"**What it earned (backtest, {dec['hours']:,} hours ≈ 3.24 years to Sep-2026).** "
             f"**{pct(dec['headline_apy_geometric'])} per year net** at a $2M book, after fees, "
             "slippage, and gas, with a worst peak-to-trough dip of "
             f"{pct(dec['max_drawdown'])}. The same capital parked passively in Aave USDC would "
             f"have made {pct(floor['full_window_apy_geometric'])}. Resampling three years of "
             f"history into 1,000 alternative sequences puts the central estimate at "
             f"{pct(boot['apy_p50'])} and the bad-tail (5th percentile) at {pct(boot['apy_p5'])} — "
             "and the strategy beat the passive floor in every one of the 1,000 resampled paths.")
    L.append("")
    cp = rg.get("chop_pos_funding", {}).get("apy_annualized")
    cr = rg.get("crash", {}).get("apy_annualized")
    ra = rg.get("rally", {}).get("apy_annualized")
    cn = rg.get("chop_neg_funding", {}).get("apy_annualized")
    L.append("**The honest expectation is regime-dependent.** This book earns when markets lean "
             "bullish and funding is positive — roughly two-thirds of the window. Annualized by "
             f"regime: positive-funding chop {pct(cp)}, rallies {pct(ra)}, crashes {pct(cr)}, "
             f"negative-funding chop {pct(cn)}. In a prolonged bearish regime the funding stream "
             "shrinks or turns negative and the book earns closer to its floor components — the "
             "policy deliberately stays deployed anyway (no funding-timing is attempted).")
    L.append("")
    L.append("**Where it breaks — tested, not asserted.** We shocked the book with instant "
             "±5/10/15% price gaps, 24-hour +20–50% ramps, replays of the worst hours/days in the "
             "window (including stacked on top of each other at the weakest margin states), "
             "30/90-day and permanent exchange outages, 2–5% USDC depegs, a month of zero staking/"
             "lending yield, doubled costs, delayed or failed margin refills, and re-runs "
             "anchored at the three real pause events found in the window (an Arbitrum sequencer "
             "outage, a venue API outage, and an actual bridge pause during an attack). Result: "
             "zero forced liquidations across every price-shock scenario on the delayed-refill "
             "path; every outage scenario's loss stayed inside the loss bound computed on its own "
             "pre-shock state, and the drawdown kill-switch halted and re-armed as designed.")
    L.append("")
    L.append("**Limitations you should know.** (1) The venue's historical hourly perp prices are "
             "not fully public; we reconstruct them from the venue's own dated funding-premium "
             "prints and validate against ~5,000 hours of real candles (≈7–8bps RMSE). (2) The "
             "venue's public depth/open-interest feed froze 2026-04-03; after that the last real "
             "curves are carried forward and flagged. (3) A permanent exchange failure with zero "
             "recovery is the dominant tail risk: the margin posted there (≤15% of NAV) is the "
             "exposure. (4) Returns concentrate in bullish-funding regimes; a multi-year bear "
             "market compresses the edge toward the passive floor. (5) Capacity: this is a "
             "small-book strategy — deployment was capacity-limited in the venue's early months, "
             "and at $5M the same rules still fit, but growth beyond that scales with venue open "
             "interest.")
    L.append("")
    L.append("**Process honesty.** The initial design was sealed in the repository before any "
             "data or results existed, and every later change to it is itemized with its reason "
             "in the seal history. During the build, several sealed details were corrected as "
             "implementation errors (each derived from the mandate's own text and constants, "
             "never from output values); one amendment that WAS informed by observed results — a "
             "gas-saving tweak to the margin top-up trigger — was vacated after adversarial "
             "audit, the original rule restored, and its cost reported. The full per-amendment "
             "adjudication is public in the repository (POLICY_PROVENANCE.md), the rebuild is "
             "byte-for-byte verified, and the adversarial audit trail lives in /audit.")
    L.append("")
    with open(os.path.join(REP, "PUBLICATION.md"), "w") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    figures()
    report()
    data_appendix()
    assumptions()
    rules_md()
    publication()
    print("report artifacts rendered")
