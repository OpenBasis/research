"""Execute the full sealed study: base runs, stress battery, bootstrap,
capacity, sensitivities, baselines/benchmarks, route stats.

Every output is a deterministic artifact under reports/tables/. Nothing here
selects or tunes policy; it measures the sealed design (DESIGN.md).
"""
import datetime as dt
import json
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import accounting as ACC  # noqa: E402
from engine import bootstrap as BS  # noqa: E402
from engine import constants as C  # noqa: E402
from engine import metrics as M  # noqa: E402
from engine import panel as PB  # noqa: E402
from engine import rules as RL  # noqa: E402
from engine import runner as RUN  # noqa: E402
from engine import scenarios as SC  # noqa: E402
import report_io as IO  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOUR = 3600


def hour_grid(index):
    t0 = index["window_start_s"]
    T = index["T_hours"]
    return t0 + HOUR * np.arange(T, dtype=np.int64)


def nav_of(res, panel):
    """Ledger NAV series (equals revaluation to within the published residual)."""
    return res.state_f[res.t_start:res.t_end, C.S_NAV] \
        + res.state_f[res.t_start:res.t_end, C.S_NAVC]


# ---------------------------------------------------------------- base + capacity
def base_runs(panel, se, sb, rules, index, regimes, sizes):
    out = {}
    rows = []
    hour_s = hour_grid(index)
    for nav0 in sizes:
        res = RUN.run_base(nav0, panel=panel, slip_e=se, slip_b=sb, rules=rules)
        assert res.status == 0, f"base run failed at {nav0}"
        resid, rv, lg = ACC.reconcile(panel, res.ovl, res.state_f, res.streams,
                                      nav0, 0, res.t_end)
        nav = nav_of(res, panel)
        apy = M.apy_geometric(nav0, res.final_nav(), res.t_end)
        # capacity binding analysis
        s_usd = res.state_f[:, C.S_SHORT_E] * panel[:, C.P_PERP_E] \
            + res.state_f[:, C.S_SHORT_B] * panel[:, C.P_PERP_B]
        tgt = 0.45 * nav
        cap_oi = 0.01 * (panel[:, C.P_OI_E] + panel[:, C.P_OI_B])
        # binding: which term of min explains achieved < target (tolerance 2%)
        short_of_target = s_usd < tgt * 0.98
        oi_bind = short_of_target & (0.01 * np.minimum(panel[:, C.P_OI_E], panel[:, C.P_OI_B])
                                     < 0.5 * tgt)
        dep_frac = float(np.mean(np.where(tgt > 0, np.minimum(s_usd / np.maximum(tgt, 1), 1.5), 0)))
        slip_drag_bps = -float(np.sum(res.streams[:, C.ST_SLIP])) / float(np.mean(nav)) \
            * (8760.0 / res.t_end) * 1e4
        cost_total = float(np.sum(res.streams[:, C.ST_FEE_PERP] + res.streams[:, C.ST_FEE_SPOT]
                                  + res.streams[:, C.ST_SLIP] + res.streams[:, C.ST_GAS]))
        lb_exc = lb_excess_max(res, panel, res.ovl, 0, res.t_end)
        assert lb_exc <= 0.01, f"base LB facing-state excess {lb_exc} at {nav0}"
        rows.append([nav0, apy, res.final_nav(), resid, dep_frac,
                     int(oi_bind.sum()), int(short_of_target.sum()),
                     slip_drag_bps, cost_total, M.max_drawdown(nav),
                     int(res.final_i[C.SI_LIQ]), int(res.final_i[C.SI_HALTS]),
                     int(res.final_i[C.SI_TRIM]), int(res.final_i[C.SI_TOPUP]),
                     lb_exc])
        out[nav0] = {"res": res, "nav": nav, "resid": resid, "apy": apy}
        if nav0 == 2e6:
            np.save(os.path.join(IO.TABLES, "nav_series_2m.npy"), nav)
            np.save(os.path.join(IO.TABLES, "deploy_frac_2m.npy"),
                    np.where(tgt > 0, np.minimum(s_usd / np.maximum(tgt, 1.0), 1.5), 0.0))
    IO.save_csv("capacity_base_runs.csv",
                ["nav0", "apy_geometric", "final_nav", "reconciliation_resid",
                 "mean_deploy_frac_of_target", "oi_bound_hours", "below_target_hours",
                 "slippage_drag_bps_ann", "total_costs_usd", "max_drawdown",
                 "liquidations", "halts", "trims", "topups",
                 "max_lb_facing_excess_usd"], rows)
    return out


# ---------------------------------------------------------------- decomposition
def decomposition(base2m, panel, index, regimes):
    res = base2m["res"]
    nav = base2m["nav"]
    hour_s = hour_grid(index)
    st = M.stream_table(res, nav)
    IO.save_json("decomposition_2m.json", {
        "headline_apy_geometric": base2m["apy"],
        "final_nav": res.final_nav(),
        "hours": int(res.t_end),
        "mean_nav": float(np.mean(nav)),
        "streams": st,
        "negative_funding_hours": int(np.sum((panel[:, C.P_FUND_E] * 0.5
                                              + panel[:, C.P_FUND_B] * 0.5) < 0)),
        "funding_paid_usd": float(np.sum(np.minimum(res.streams[:, C.ST_FUNDING], 0.0))),
        "funding_received_usd": float(np.sum(np.maximum(res.streams[:, C.ST_FUNDING], 0.0))),
        "reconciliation_max_residual": base2m["resid"],
        "max_drawdown": M.max_drawdown(nav),
    })
    yr = M.yearly_table(nav, hour_s, 2e6)
    IO.save_csv("per_year_2m.csv", ["year", "hours", "apy_geometric"],
                [[r["year"], r["hours"], r["apy_geometric"]] for r in yr])
    rg = M.regime_table(nav, regimes, 0, 2e6)
    IO.save_csv("per_regime_2m.csv", ["regime", "hours", "apy_annualized"],
                [[r["regime"], r["hours"], r["apy_annualized"]] for r in rg])
    return st


# ---------------------------------------------------------------- stress battery
def anchor_lb(base, panel, h0):
    """The anchor's ACTUAL loss bound on the pre-shock facing state (C5/A7):
    LB = E + |net delta| + 0.5*S (base path has q = 1)."""
    sfh = base.state_f[h0]
    pe = panel[h0, C.P_SPOT_E]
    pb = panel[h0, C.P_SPOT_B]
    s_e = sfh[C.S_SHORT_E] * panel[h0, C.P_PERP_E]
    s_b = sfh[C.S_SHORT_B] * panel[h0, C.P_PERP_B]
    nd = abs(sfh[C.S_ETH_UNITS] * pe - s_e) + abs(sfh[C.S_BTC_UNITS] * pb - s_b)
    return sfh[C.S_VENUE_EQ] + nd + 0.5 * (s_e + s_b)


def count_rearms(r, h0_used, t_end):
    halted = r.state_i[h0_used + 1:t_end, C.SI_HALTED]
    if len(halted) < 2:
        return 0
    return int(np.sum((halted[:-1] == 1) & (halted[1:] == 0)))


def lb_excess_max(r, panel, ovl, t0, t1):
    """Max facing-state LB excess over fresh recorded hours (R1-B01 assertion):
    LB = E*q + |net delta| + 0.5*S vs 0.40*NAV, recomputed from states."""
    sf = r.state_f[t0:t1]
    si = r.state_i[t0:t1]
    me = ovl[t0:t1, C.O_PXMULT_E]
    mb = ovl[t0:t1, C.O_PXMULT_B]
    qq = ovl[t0:t1, C.O_USDC_PX]
    pe = panel[t0:t1, C.P_SPOT_E] * me
    pb = panel[t0:t1, C.P_SPOT_B] * mb
    ppe = panel[t0:t1, C.P_PERP_E] * me
    ppb = panel[t0:t1, C.P_PERP_B] * mb
    pend = sf[:, C.S_PEND0] + sf[:, C.S_PEND1] + sf[:, C.S_PEND2] + sf[:, C.S_PEND3]
    nav = sf[:, C.S_ETH_UNITS] * pe + sf[:, C.S_BTC_UNITS] * pb \
        + (sf[:, C.S_VENUE_EQ] + sf[:, C.S_RESERVE] + pend) * qq
    s_e = sf[:, C.S_SHORT_E] * ppe
    s_b = sf[:, C.S_SHORT_B] * ppb
    nd = np.abs(sf[:, C.S_ETH_UNITS] * pe - s_e) + np.abs(sf[:, C.S_BTC_UNITS] * pb - s_b)
    lb = sf[:, C.S_VENUE_EQ] * qq + nd + 0.5 * (s_e + s_b)
    fresh = (panel[t0:t1, C.P_STALE] == 0.0) & (si[:, C.SI_STALE_RUN] == 0)
    exc = (lb - 0.40 * nav)[fresh]
    return float(exc.max()) if len(exc) else 0.0


def census_specs(panel, T, index):
    """F8 census-anchored concurrent-shock runs (DESIGN §8 residual): the
    documented route-pause event overlaid with the worst F1 gap at extended
    delays. Built from the pinned census artifact."""
    census_path = os.path.join(ROOT, "data", "raw", "census", "census.json")
    if not os.path.exists(census_path):
        return [], None
    with open(census_path) as f:
        census = json.load(f)
    specs = []
    for ev in census.get("events", []):
        if not ev.get("route_relevant"):
            continue
        h = (ev["start_epoch_s"] - index["window_start_s"]) // 3600
        if h < 25 or h > T - 200:
            continue
        for lat in (2, 8):
            specs.append({"name": f"F8_census_{ev['id']}_delay{lat}h",
                          "family": "F8", "horizon": 168, "event_hours": 1,
                          "latency": lat, "fixed_anchor": int(h),
                          "ovl": (lambda hh: SC.ovl_gap(T, hh, 1.15, 1.15))})
    return specs, census


def stress_battery(base2m, panel, se, sb, rules, index):
    res_b = base2m["res"]
    T = panel.shape[0]
    cat, extremes = SC.build_catalog(res_b, panel, T)
    anchors = SC.pick_anchors(res_b, panel, extremes)
    IO.save_json("stress_anchors.json",
                 {str(h): lbl for h, lbl in anchors.items()})
    cspecs, census = census_specs(panel, T, index)
    rows = []
    tail_violations = []

    def run_one(spec, h0, alabel, path, lat):
        r, ovl, t_end, meta = SC.run_scenario(res_b, panel, se, sb, spec, h0,
                                              lat, rules)
        h0u = meta["h0_used"]
        pre = res_b.state_f[h0u, C.S_NAV] + res_b.state_f[h0u, C.S_NAVC]
        navs = r.state_f[r.t_start:t_end, C.S_NAV] + r.state_f[r.t_start:t_end, C.S_NAVC]
        end_nav = navs[-1]
        trough = float(np.min(navs))
        total = math.fsum(math.fsum(row) for row in r.streams[r.t_start:t_end])
        conserve = abs((end_nav - pre) - total)
        liq = int(r.final_i[C.SI_LIQ] - res_b.state_i[h0u, C.SI_LIQ])
        trims = int(r.final_i[C.SI_TRIM] - res_b.state_i[h0u, C.SI_TRIM])
        halts = int(r.final_i[C.SI_HALTS] - res_b.state_i[h0u, C.SI_HALTS])
        topups = int(r.final_i[C.SI_TOPUP] - res_b.state_i[h0u, C.SI_TOPUP])
        rearms = count_rearms(r, h0u, t_end)
        resid, _, _ = ACC.reconcile(panel, ovl, r.state_f, r.streams,
                                    pre, r.t_start, t_end)
        loss_end = (end_nav - pre) / pre
        loss_trough = (trough - pre) / pre
        lb_a = anchor_lb(res_b, panel, h0u)
        lb_frac = lb_a / pre
        # tolerance aligned with the explicit $0.01 enforcement tolerance
        # (R2-N01: the anchor LB carries the same subcent numerical residual
        # as the enforced facing state)
        lb_cap_ok = lb_a <= 0.40 * pre + 0.01
        lb_exc = lb_excess_max(r, panel, ovl, r.t_start, t_end)
        fails_req = int(spec.get("failures_requested", 0))
        fails_act = int(r.final_i[C.SI_FAILS] - res_b.state_i[h0u, C.SI_FAILS])
        if fails_req > 0 and fails_act != fails_req:
            tail_violations.append([spec["name"], alabel, path,
                                    "failed_attempt_mismatch", fails_act])
        if lb_exc > 0.01:
            tail_violations.append([spec["name"], alabel, path,
                                    "lb_facing_state_excess", lb_exc])
        # certification gates (DESIGN §9 as amended by A7)
        gate_ok = (r.status == 0 and conserve <= 1e-6 and resid <= 1e-8
                   and meta["coverage_complete"])
        extra = ""
        if spec.get("depeg"):
            # amplification vs proportional USDC exposure, on the
            # base-counterfactual difference (isolates the injected effect)
            sfh = res_b.state_f[h0u]
            usdc_share = (sfh[C.S_VENUE_EQ] + sfh[C.S_RESERVE]
                          + sfh[C.S_PEND0] + sfh[C.S_PEND1]
                          + sfh[C.S_PEND2] + sfh[C.S_PEND3]) / pre
            prop = spec["depeg"] * usdc_share
            base_navs = res_b.state_f[r.t_start:t_end, C.S_NAV] \
                + res_b.state_f[r.t_start:t_end, C.S_NAVC]
            excess = float(np.max(base_navs - navs)) / pre
            amp = excess - prop
            extra = "%.6f" % amp
            if amp > 0.01 + 1e-12:
                tail_violations.append([spec["name"], alabel, path,
                                        "amplification>1pp", amp])
        if not gate_ok:
            tail_violations.append([spec["name"], alabel, path,
                                    "certification_gate", r.status])
        if spec["family"] in ("F1", "F2", "F3") and liq > 0:
            tail_violations.append([spec["name"], alabel, path,
                                    "liquidation", liq])
        if spec["family"] == "F4":
            # C5/A7 predicate: loss vs the anchor's ACTUAL LB (R1-M03);
            # LB <= 40% NAV is reported separately via lb_cap_ok
            if -loss_end > lb_frac + 1e-9 or -loss_trough > lb_frac + 1e-9:
                tail_violations.append([spec["name"], alabel, path,
                                        "loss>anchor_LB", loss_end])
        rows.append([spec["name"], spec["family"], meta["h0_requested"], h0u,
                     alabel, path, r.status, loss_end, loss_trough, liq, trims,
                     halts, rearms, topups, conserve, resid,
                     meta["hours_required"] if meta["hours_required"] is not None else "sim_end",
                     meta["hours_simulated"],
                     spec.get("event_hours") if spec.get("event_hours") is not None else "sim_end",
                     int(meta["coverage_complete"]), lb_a, lb_frac,
                     int(lb_cap_ok), lb_exc, fails_req, fails_act,
                     int(gate_ok), extra])

    for spec in cat:
        for h0, alabel in anchors.items():
            for path, lat in (("normal", 0), ("stressed", 2)):
                if spec.get("latency") is not None and path == "normal":
                    continue  # F8 delay/failed variants are stressed-path only
                run_one(spec, h0, alabel, path, spec.get("latency", lat))
    for spec in cspecs:
        run_one(spec, spec["fixed_anchor"], "census_event", "stressed",
                spec["latency"])

    IO.save_csv("stress_battery.csv",
                ["scenario", "family", "anchor_requested", "anchor_used",
                 "anchor_label", "route_path", "status", "loss_end_frac",
                 "loss_trough_frac", "liquidations", "trims", "halts", "rearms",
                 "topups", "conservation_gap_usd", "reconciliation_resid",
                 "hours_required", "hours_simulated", "event_hours",
                 "coverage_complete", "lb_anchor_usd", "lb_anchor_frac",
                 "lb_cap_ok", "max_lb_facing_excess_usd",
                 "topup_failures_requested", "topup_failures_actual",
                 "certification_gate_ok", "depeg_amplification"],
                rows)
    IO.save_csv("mandated_tail_violations.csv",
                ["scenario", "anchor", "path", "kind", "value"],
                tail_violations)
    IO.save_json("historical_extremes.json",
                 {f"{hz}h": {d: {"start_hour": int(v[0]), "end_hour": int(v[1]),
                                 "basket_return": v[2]}
                             for d, v in ext.items()}
                  for hz, ext in extremes.items()})
    return len(tail_violations)


# ---------------------------------------------------------------- cost doubling (full window)
def cost_doubling(panel, se, sb, rules):
    T = panel.shape[0]
    ovl = SC.ovl_cost_mult(T, 2.0)
    res = RUN.run(panel, se, sb, RL.params_vector(rules, 2e6), ovl=ovl)
    assert res.status == 0
    nav = nav_of(res, panel)
    # R1-B07: the residual is MEASURED, never a placeholder
    resid, _, _ = ACC.reconcile(panel, ovl, res.state_f, res.streams,
                                2e6, 0, res.t_end)
    return {"apy_geometric": M.apy_geometric(2e6, res.final_nav(), res.t_end),
            "final_nav": res.final_nav(),
            "max_drawdown": M.max_drawdown(nav),
            "liquidations": int(res.final_i[C.SI_LIQ]),
            "halts": int(res.final_i[C.SI_HALTS]),
            "reconciliation_resid": resid}


# ---------------------------------------------------------------- bootstrap
def bootstrap(panel, se, sb, rules, index):
    bs = BS.run_bootstrap(panel, se, sb, rules, rules["operating_point_usd"],
                          rules["bootstrap"]["paths"],
                          rules["bootstrap"]["block_hours"], rules["seed"])
    q = lambda a, p: float(np.quantile(a, p))
    out = {
        "paths": int(len(bs["apy"])),
        "block_hours": rules["bootstrap"]["block_hours"],
        "seed": rules["seed"],
        "apy_p50": q(bs["apy"], 0.50), "apy_p5": q(bs["apy"], 0.05),
        "apy_p1": q(bs["apy"], 0.01),
        "apy_mean": float(np.mean(bs["apy"])),
        "floor_apy_p50": q(bs["apy_floor"], 0.50),
        "floor_apy_p5": q(bs["apy_floor"], 0.05),
        "floor_apy_p1": q(bs["apy_floor"], 0.01),
        "paths_with_liquidation": int(np.sum(bs["liq"] > 0)),
        "paths_with_halt": int(np.sum(bs["halts"] > 0)),
        "paths_failed_status": int(np.sum(bs["status"] != 0)),
        "beats_floor_share": float(np.mean(bs["apy"] > bs["apy_floor"])),
        "excess_p5": q(bs["apy"] - bs["apy_floor"], 0.05),
    }
    IO.save_json("bootstrap_2m.json", out)
    IO.save_csv("bootstrap_paths.csv",
                ["path", "apy", "floor_apy", "liquidations", "halts", "status"],
                [[i, bs["apy"][i], bs["apy_floor"][i], int(bs["liq"][i]),
                  int(bs["halts"][i]), int(bs["status"][i])]
                 for i in range(len(bs["apy"]))])
    return out


# ---------------------------------------------------------------- sensitivities
def sensitivities(panel, se, sb, rules, cost2):
    rows = []

    def one(label, params=None, panel_mod=None, ovl=None):
        pp = panel if panel_mod is None else panel_mod
        p = params if params is not None else RL.params_vector(rules, 2e6)
        res = RUN.run(pp, se, sb, p, ovl=ovl)
        assert res.status == 0, label
        nav = res.state_f[:res.t_end, C.S_NAV] + res.state_f[:res.t_end, C.S_NAVC]
        resid, _, _ = ACC.reconcile(pp, res.ovl if ovl is None else ovl,
                                    res.state_f, res.streams, 2e6, 0, res.t_end)
        rows.append([label, M.apy_geometric(2e6, res.final_nav(), res.t_end),
                     res.final_nav(), M.max_drawdown(nav),
                     int(res.final_i[C.SI_LIQ]), int(res.final_i[C.SI_HALTS]), resid])

    one("base_n45")
    for n in (0.30, 0.40):
        p = RL.params_vector(rules, 2e6)
        p[C.PR_N_TARGET] = n
        one(f"n_stepdown_{int(n * 100)}", params=p)
    pz = panel.copy()
    pz[:, C.P_AAVE_G] = 0.0
    one("reserve_zero_yield", panel_mod=pz)
    rows.append(["cost_doubling", cost2["apy_geometric"], cost2["final_nav"],
                 cost2["max_drawdown"], cost2["liquidations"], cost2["halts"],
                 cost2["reconciliation_resid"]])
    IO.save_csv("sensitivities.csv",
                ["variant", "apy_geometric", "final_nav", "max_drawdown",
                 "liquidations", "halts", "reconciliation_resid"], rows)


# ---------------------------------------------------------------- baselines & benchmarks
def baselines(panel, index, base2m, boot):
    PROC = os.path.join(ROOT, "data", "processed")
    hour_s = hour_grid(index)
    T = index["T_hours"]
    aave_g = panel[:, C.P_AAVE_G]
    floor_nav = 2e6 * np.cumprod(1.0 + aave_g)
    np.save(os.path.join(IO.TABLES, "floor_nav_series_2m.npy"), floor_nav)
    floor_apy = M.apy_geometric(2e6, floor_nav[-1], T)
    yr_floor = M.yearly_table(floor_nav, hour_s, 2e6)
    IO.save_json("floor_baseline.json", {
        "description": "no-trade floor: same capital 100% in Aave v3 Arbitrum USDC (dated APY, C19 cutover)",
        "full_window_apy_geometric": floor_apy,
        "bootstrap_p5": boot["floor_apy_p5"],
        "per_year": yr_floor,
        "strategy_minus_floor_full_window_bps": (base2m["apy"] - floor_apy) * 1e4,
        "strategy_minus_floor_bootstrap_p5_bps": (boot["apy_p5"] - boot["floor_apy_p5"]) * 1e4,
        "s5_full_window_pass": bool(base2m["apy"] > floor_apy),
        "s5_bootstrap_p5_pass": bool(boot["apy_p5"] > boot["floor_apy_p5"]),
    })

    # benchmark table on common windows
    bench_series = {
        "tbill_bey": np.load(os.path.join(PROC, "bench_tbill_g.npy")),
        "steth": np.load(os.path.join(PROC, "bench_steth_g.npy")),
        "aave_usdc": np.load(os.path.join(PROC, "bench_aave_g.npy")),
        "susde": np.load(os.path.join(PROC, "bench_susde_g.npy")),
        "sdai": np.load(os.path.join(PROC, "bench_sdai_g.npy")),
    }
    # floor composite = the book's own floor stack: 50% stETH + 50% zero (BTC)
    bench_series["floor_composite_50steth_50zero"] = 0.5 * bench_series["steth"]
    nav2 = base2m["nav"]
    rows = []
    for name, g in bench_series.items():
        valid = ~np.isnan(g)
        if not valid.any():
            continue
        i0 = int(np.argmax(valid))
        gs = g[i0:]
        n = len(gs)
        b_apy = float(np.expm1(np.sum(np.log1p(gs)) * 8760.0 / n))
        s_apy = M.apy_geometric(nav2[i0 - 1] if i0 > 0 else 2e6, nav2[-1], n)
        rows.append([name, i0,
                     dt.datetime.fromtimestamp(hour_s[i0], dt.timezone.utc).strftime("%Y-%m-%d"),
                     n, b_apy, s_apy, (s_apy - b_apy) * 1e4, (b_apy - s_apy) * 1e4])
    IO.save_csv("benchmarks.csv",
                ["benchmark", "start_hour_idx", "common_window_start", "hours",
                 "benchmark_apy", "strategy_apy_same_window",
                 "strategy_edge_bps", "benchmark_edge_bps"], rows)


# ---------------------------------------------------------------- route stats
def _weighted_quantile(vals, wts, p):
    """Quantile of a discrete distribution given (value, weight) pairs."""
    order = np.argsort(vals)
    v = np.asarray(vals)[order]
    w = np.asarray(wts)[order]
    cw = np.cumsum(w) / np.sum(w)
    i = int(np.searchsorted(cw, p, side="left"))
    return float(v[min(i, len(v) - 1)])


def route_stats():
    """Per-leg route evidence and composition (R1-M02 / R2-B02).

    Legs (every interval accounted for):
      W  Aave-withdraw tx : submission allowance (STATED assumption) + inclusion
                            interval (per-block-gap PROXY, individual gaps)
      T  transfer tx      : submission allowance + inclusion interval (same proxy)
      C  bridge credit    : MEASURED block-timestamp -> HL-ledger-credit delta.
                            This interval starts AT the block containing the
                            transfer, so it does NOT include T's submission or
                            inclusion — which is why W and T carry their own.
    Composition: exact discrete convolution of the empirical leg distributions
    under a STATED independence assumption (the sealed C13 rule: 'else convolved
    independently'), plus a dependence-robust quantile-sum bound
    (for any joint dependence, q_p(sum X_i) <= sum q_{p_i}(X_i)
    whenever sum(1-p_i) <= 1-p).
    """
    with open(os.path.join(ROOT, "data", "raw", "bridge", "deposit_credit_lineage_v2.json")) as f:
        lineage = json.load(f)
    samples = [s for s in lineage["samples"] if "credit_latency_s" in s]
    lat = np.array(sorted(s["credit_latency_s"] for s in samples))
    with open(os.path.join(ROOT, "data", "raw", "bridge", "block_gap_samples.json")) as f:
        gap_art = json.load(f)
    gaps = np.array(sorted(g for w in gap_art["windows"]
                           for g in w.get("consecutive_gaps_s", [])), dtype=np.float64)
    with open(os.path.join(ROOT, "data", "raw", "bridge", "bridge_contract_deployment.json")) as f:
        deploy = json.load(f)

    q = lambda a, p: float(np.quantile(a, p)) if len(a) else None
    gq = {"p50": q(gaps, 0.50), "p95": q(gaps, 0.95), "p99": q(gaps, 0.99),
          "max": float(gaps.max()), "n_samples": int(len(gaps)),
          "granularity_note": "Arbitrum block timestamps have 1-second granularity; "
                              "individual gaps are measured at that granularity"}
    cq = {"p50": q(lat, 0.50), "p95": q(lat, 0.95), "p99": q(lat, 0.99),
          "min": float(lat.min()), "max": float(lat.max()), "n_samples": int(len(lat))}

    SUBMIT_ALLOW = 5.0  # per-tx submission allowance — STATED assumption, not a measurement

    # exact discrete convolution under STATED independence:
    # total = 2*SUBMIT + gap_W + gap_T + credit
    gap_vals, gap_counts = np.unique(gaps, return_counts=True)
    gap_p = gap_counts / gap_counts.sum()
    # pmf of gap_W + gap_T (outer product of the small discrete supports)
    sum_vals = (gap_vals[:, None] + gap_vals[None, :]).ravel()
    sum_p = (gap_p[:, None] * gap_p[None, :]).ravel()
    # combine with the 176 credit samples (each weight 1/n)
    tot_vals = (sum_vals[:, None] + lat[None, :]).ravel() + 2.0 * SUBMIT_ALLOW
    tot_w = np.repeat(sum_p, len(lat)) / len(lat)
    conv = {p: _weighted_quantile(tot_vals, tot_w, float(p[1:]) / 100.0)
            for p in ("p50", "p95", "p99")}

    # dependence-robust bound: q_p(sum) <= sum q_{pi} when sum(1-pi) <= 1-p
    def robust_bound(p_target):
        pi = 1.0 - (1.0 - p_target) / 3.0  # split the tail budget over 3 random legs
        return 2.0 * SUBMIT_ALLOW + q(gaps, pi) + q(gaps, pi) + q(lat, pi)

    bounds = {"q95_bound": robust_bound(0.95), "q99_bound": robust_bound(0.99),
              "theorem": "for ANY joint dependence, q_p(X_W+X_T+X_C) <= "
                         "q_p1(X_W)+q_p2(X_T)+q_p3(X_C) whenever (1-p1)+(1-p2)+(1-p3) <= 1-p; "
                         "here each pi = 1-(1-p)/3"}

    out = {
        "traceability": {
            "n_matched_samples": int(len(lat)),
            "fields_per_sample": ["window", "tx_hash", "log_index", "block_number",
                                  "onchain_ts", "from_address", "amount_usdc",
                                  "hl_credit_time_ms", "hl_ledger_hash",
                                  "credit_latency_s"],
            "example": samples[0] if samples else None,
            "artifact": "data/raw/bridge/deposit_credit_lineage_v2.json",
            "superseded_note": "the 40-block span MEANS embedded in the lineage artifact "
                               "are span averages, not individual gaps; they are NOT used — "
                               "the dedicated per-gap artifact below replaces them",
        },
        "windows": sorted({s["window"] for s in lineage["samples"]}),
        "legs": {
            "W_aave_withdraw_tx": {
                "submission_s": {"value": SUBMIT_ALLOW, "kind": "STATED ASSUMPTION",
                                 "note": "operator-to-sequencer submission; not measured"},
                "inclusion_s": {"kind": "PROXY from measured individual inter-block gaps",
                                "distribution": gq,
                                "artifact": "data/raw/bridge/block_gap_samples.json",
                                "note": "the inclusion interval is represented by the dated "
                                        "block-gap proxy above, not a measured transaction "
                                        "wait; Arbitrum's ordering is modified FCFS with "
                                        "Timeboost (a default ~200ms delay applies to "
                                        "non-express transactions and can defer inclusion "
                                        "to a later block), so no universal one-block "
                                        "inclusion maximum is implied — residual inclusion "
                                        "variability sits under the stated submission "
                                        "allowance and, operationally, the stressed-path "
                                        "blanket delay (R3-N01)"},
            },
            "T_transfer_tx": {
                "submission_s": {"value": SUBMIT_ALLOW, "kind": "STATED ASSUMPTION"},
                "inclusion_s": {"kind": "PROXY (same gap distribution)",
                                "note": "the credit delta below STARTS at T's block, so T's "
                                        "submission/inclusion are counted here, not there"},
            },
            "C_bridge_credit": {
                "kind": "MEASURED (block timestamp -> HL ledger credit), 176 samples",
                "delta_s": cq,
            },
        },
        "composition": {
            "independence_estimate_s": conv,
            "independence_note": "exact discrete convolution of the empirical leg "
                                 "distributions under a STATED independence assumption "
                                 "(DESIGN C13: 'else convolved independently')",
            "dependence_robust_bound_s": bounds,
        },
        "normal_path_hourly_bucket_conclusion":
            "under the stated assumptions, the independence estimate p99 and the "
            "any-dependence q99 bound are both tens of seconds — more than 60x below one "
            "hourly bucket — so a top-up decided at hour t is modeled as landing within "
            "bucket t on the normal path (C13). This conclusion rests on the labeled "
            "assumptions above, and the certified stress path does not use it (blanket +2h).",
        "bridge_first_activity_evidence": deploy,
        "lineage_coverage_note":
            "matched samples span 2024-01..2026-09; a gap-free adaptive eth_getLogs sweep "
            "of every block from the window start found ZERO USDC transfers to the sampled "
            "Bridge2 contract before its first observed deposit at "
            f"{deploy['first_observed_transfer']['ts_utc']} "
            f"(tx {deploy['first_observed_transfer']['tx_hash']}) — earlier deposits used "
            "the predecessor bridge contract. The Round-1 'pre-native-USDC era' explanation "
            "and the Round-2 probe-bisected bound were both superseded by this exhaustive "
            "evidence.",
    }
    IO.save_json("route_latency.json", out)


# ---------------------------------------------------------------- main
def main():
    t0 = time.time()
    os.makedirs(IO.TABLES, exist_ok=True)
    panel, se, sb, index = RUN.load_processed()
    regimes = np.load(os.path.join(ROOT, "data", "processed", "regimes.npy"))
    rules = RL.load_rules()
    sizes = rules["sizes_usd"]

    print("== base + capacity runs ==")
    bases = base_runs(panel, se, sb, rules, index, regimes, sizes)
    base2m = bases[rules["operating_point_usd"]]
    print("   2M APY %.4f  resid %.2e" % (base2m["apy"], base2m["resid"]))

    print("== decomposition ==")
    decomposition(base2m, panel, index, regimes)

    print("== stress battery ==")
    nviol = stress_battery(base2m, panel, se, sb, rules, index)
    print("   mandated-tail violations:", nviol)

    print("== cost doubling ==")
    cost2 = cost_doubling(panel, se, sb, rules)

    print("== bootstrap ==")
    boot = bootstrap(panel, se, sb, rules, index)
    print("   p50 %.4f p5 %.4f p1 %.4f liq-paths %d"
          % (boot["apy_p50"], boot["apy_p5"], boot["apy_p1"],
             boot["paths_with_liquidation"]))

    print("== sensitivities ==")
    sensitivities(panel, se, sb, rules, cost2)

    print("== baselines & benchmarks ==")
    baselines(panel, index, base2m, boot)

    print("== route stats ==")
    route_stats()

    # base-run operational census for the report
    res = base2m["res"]
    IO.save_json("ops_census_2m.json", {
        "stale_hours": int(index["stale_hours_total"]),
        "deadman_engaged_hours": int(np.sum(res.state_i[:, C.SI_STALE_RUN]
                                            >= 2)),
        "depth_oi_stale_hours": int(index["depth_oi_stale_hours"]),
        "topups": int(res.final_i[C.SI_TOPUP]),
        "trims": int(res.final_i[C.SI_TRIM]),
        "halts": int(res.final_i[C.SI_HALTS]),
        "liquidations": int(res.final_i[C.SI_LIQ]),
        "gap_census": index["gap_census"],
        "perp_reconstruction_validation": index["perp_reconstruction_validation"],
        "window": {"start": index["window_start_iso"], "end": index["window_end_iso"],
                   "hours": index["T_hours"]},
    })
    print("done in %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
