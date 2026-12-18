"""Stress-battery catalog (DESIGN §9): declarative scenario specs compiled to
overlay arrays. Zero engine code per scenario — every family runs through the
identical core loop.

Loss accounting: losses vs PRE-SHOCK base NAV (revaluation at the anchor hour);
principal conservation asserted per scenario: |dNAV - sum(streams)| <= 1e-6.
"""
import numpy as np

from . import constants as C
from . import runner as RUN

HOUR_WEEK = 168


# ------------------------------------------------------------- overlay builders
def ovl_identity(T):
    return RUN.identity_overlay(T)


def ovl_gap(T, h0, mult_e, mult_b):
    o = ovl_identity(T)
    o[h0 + 1:, C.O_PXMULT_E] = mult_e
    o[h0 + 1:, C.O_PXMULT_B] = mult_b
    return o


def ovl_ramp(T, h0, total_move):
    o = ovl_identity(T)
    for i in range(1, 25):
        t = h0 + i
        if t < T:
            m = 1.0 + total_move * (i / 24.0)
            o[t, C.O_PXMULT_E] = m
            o[t, C.O_PXMULT_B] = m
    if h0 + 25 < T:
        o[h0 + 25:, C.O_PXMULT_E] = 1.0 + total_move
        o[h0 + 25:, C.O_PXMULT_B] = 1.0 + total_move
    return o


def ovl_replay(T, h0, rets_e, rets_b):
    """Inject historical per-asset return sequences from h0+1, then hold level."""
    o = ovl_identity(T)
    me, mb = 1.0, 1.0
    for i, (re_, rb_) in enumerate(zip(rets_e, rets_b)):
        t = h0 + 1 + i
        if t >= T:
            break
        me *= (1.0 + re_)
        mb *= (1.0 + rb_)
        o[t, C.O_PXMULT_E] = me
        o[t, C.O_PXMULT_B] = mb
    if h0 + 1 + len(rets_e) < T:
        o[h0 + 1 + len(rets_e):, C.O_PXMULT_E] = me
        o[h0 + 1 + len(rets_e):, C.O_PXMULT_B] = mb
    return o


def ovl_venue_death(T, h0, outage_hours, recovery_frac):
    """outage_hours None => permanent."""
    o = ovl_identity(T)
    if outage_hours is None:
        o[h0 + 1:, C.O_VENUE_DEAD] = 1.0
    else:
        end = min(h0 + 1 + outage_hours, T)
        o[h0 + 1:end, C.O_VENUE_DEAD] = 1.0
        if end < T:
            o[end, C.O_RECOVERY] = recovery_frac
    return o


def ovl_depeg(T, h0, q, dur_hours):
    o = ovl_identity(T)
    end = min(h0 + 1 + dur_hours, T)
    o[h0 + 1:end, C.O_USDC_PX] = q
    return o


def ovl_zero_floor(T, h0, dur_hours):
    o = ovl_identity(T)
    end = min(h0 + 1 + dur_hours, T)
    o[h0 + 1:end, C.O_FLOOR_MULT] = 0.0
    return o


def ovl_cost_mult(T, mult):
    o = ovl_identity(T)
    o[:, C.O_COST_MULT] = mult
    return o


def ovl_failed_topups(T, h0, k_failures):
    """Stressed-path shock where the first k ATTEMPTED top-up landings after h0
    fail. Attempt-aware (R2-B01): the overlay arms a failure budget of k at
    h0+1; the engine fails the next k actual landings from the cloned state,
    whatever hours the netting-driven retry cadence puts them at."""
    o = ovl_identity(T)
    if h0 + 1 < T:
        o[h0 + 1, C.O_TOPUP_FAIL] = float(k_failures)
    return o


# ------------------------------------------------------------- anchor selection
def margin_headroom(base, panel):
    """Headroom = venue equity - maintenance, per hour; NaN where no shorts."""
    sfh = base.state_f
    s_usd = sfh[:, C.S_SHORT_E] * panel[:, C.P_PERP_E] + sfh[:, C.S_SHORT_B] * panel[:, C.P_PERP_B]
    maint = base.params[C.PR_MAINT] * s_usd
    hr = sfh[:, C.S_VENUE_EQ] - maint
    hr = np.where(s_usd > 0, hr / np.maximum(s_usd, 1e-9), np.nan)  # per-notional
    return hr


def worst_moves(panel, horizon):
    """(start, end, basket_return) of the worst up and worst down equal-weight
    basket moves over `horizon` hours."""
    pe = panel[:, C.P_SPOT_E]
    pb = panel[:, C.P_SPOT_B]
    T = len(pe)
    b = 0.5 * pe / pe[0] + 0.5 * pb / pb[0]
    r = b[horizon:] / b[:T - horizon] - 1.0
    i_dn = int(np.argmin(r))
    i_up = int(np.argmax(r))
    return {"down": (i_dn, i_dn + horizon, float(r[i_dn])),
            "up": (i_up, i_up + horizon, float(r[i_up]))}


def pick_anchors(base, panel, extremes):
    """DESIGN C18: median-headroom hour, 3 minimum-headroom hours, and the hour
    preceding each historical-extreme window. Deduplicated, sorted."""
    hr = margin_headroom(base, panel)
    valid = np.where(~np.isnan(hr))[0]
    # exclude the last week so every scenario has a measurement horizon
    valid = valid[(valid > 24) & (valid < len(hr) - HOUR_WEEK - 26)]
    anchors = {}
    if len(valid):
        med = valid[int(np.argsort(hr[valid])[len(valid) // 2])]
        anchors[int(med)] = "median_headroom"
        order = valid[np.argsort(hr[valid])]
        picked = []
        for h in order:
            if all(abs(h - p) > HOUR_WEEK for p in picked):
                picked.append(int(h))
            if len(picked) == 3:
                break
        for i, h in enumerate(picked):
            anchors[h] = f"min_headroom_{i + 1}"
    for hz, ext in extremes.items():
        for d in ("down", "up"):
            s = ext[d][0]
            h = max(1, s - 1)
            if h < len(hr) - HOUR_WEEK - 26:
                anchors.setdefault(int(h), f"pre_extreme_{hz}h_{d}")
    return dict(sorted(anchors.items()))


# ------------------------------------------------------------- catalog
def build_catalog(base, panel, T):
    """Return list of scenario dicts: name, family, anchor-dependent overlay
    factory (h0 -> overlay), and measurement horizon in hours (None = sim end)."""
    ex = {hz: worst_moves(panel, hz) for hz in (1, 4, 24)}
    cat = []

    # F1 gaps: sign x magnitude x scope
    for mag in (0.05, 0.10, 0.15):
        for sign in (+1.0, -1.0):
            m = 1.0 + sign * mag
            cat.append({"name": f"F1_gap_market_{'+' if sign > 0 else '-'}{int(mag * 100)}",
                        "family": "F1", "horizon": HOUR_WEEK, "event_hours": 1,
                        "ovl": (lambda mm: lambda h0: ovl_gap(T, h0, mm, mm))(m)})
            cat.append({"name": f"F1_gap_largest_{'+' if sign > 0 else '-'}{int(mag * 100)}",
                        "family": "F1", "horizon": HOUR_WEEK, "event_hours": 1, "largest": True,
                        "ovl_largest": (lambda mm: lambda h0, eth_is_largest:
                                        ovl_gap(T, h0, mm if eth_is_largest else 1.0,
                                                1.0 if eth_is_largest else mm))(m)})

    # F2 ramps (market-wide, up = adverse for shorts)
    for mv in (0.20, 0.30, 0.40, 0.50):
        cat.append({"name": f"F2_ramp_+{int(mv * 100)}", "family": "F2", "horizon": HOUR_WEEK, "event_hours": 24,
                    "ovl": (lambda v: lambda h0: ovl_ramp(T, h0, v))(mv)})

    # F3 historical extremes replayed (both directions, each horizon)
    pe = panel[:, C.P_SPOT_E]
    pb = panel[:, C.P_SPOT_B]
    for hz, ext in ex.items():
        for d in ("down", "up"):
            s, e, _ = ext[d]
            re_ = pe[s + 1:e + 1] / pe[s:e] - 1.0
            rb_ = pb[s + 1:e + 1] / pb[s:e] - 1.0
            cat.append({"name": f"F3_hist_{hz}h_{d}", "family": "F3", "horizon": HOUR_WEEK, "event_hours": int(e - s),
                        "ovl": (lambda a, b: lambda h0: ovl_replay(T, h0, a, b))(re_, rb_)})

    # F4 venue death
    for oh, label in ((720, "30d"), (2160, "90d")):
        for rec in (0.0, 0.5):
            cat.append({"name": f"F4_outage_{label}_rec{int(rec * 100)}", "family": "F4",
                        "horizon": oh + HOUR_WEEK, "event_hours": oh,
                        "ovl": (lambda o, r: lambda h0: ovl_venue_death(T, h0, o, r))(oh, rec)})
    cat.append({"name": "F4_permanent", "family": "F4", "horizon": None, "event_hours": None,
                "ovl": (lambda h0: ovl_venue_death(T, h0, None, 0.0))})

    # F5 depeg + zero floor
    for qq in (0.98, 0.95):
        cat.append({"name": f"F5_depeg_{int((1 - qq) * 100)}pct", "family": "F5",
                    "horizon": 720 + HOUR_WEEK, "event_hours": 720, "depeg": 1.0 - qq,
                    "ovl": (lambda v: lambda h0: ovl_depeg(T, h0, v, 720))(qq)})
    cat.append({"name": "F5_zero_floor_30d", "family": "F5", "horizon": 720 + HOUR_WEEK, "event_hours": 720,
                "ovl": (lambda h0: ovl_zero_floor(T, h0, 720))})

    # F8 residuals: delay sweep on the worst F1 gap; failed top-up attempts
    for lat in (4, 8):
        cat.append({"name": f"F8_delay_{lat}h_gap+15", "family": "F8", "horizon": HOUR_WEEK, "event_hours": 1,
                    "latency": lat,
                    "ovl": (lambda h0: ovl_gap(T, h0, 1.15, 1.15))})
    for k in (1, 2):
        cat.append({"name": f"F8_failed_topup_x{k}_gap+15", "family": "F8", "horizon": HOUR_WEEK, "event_hours": 1,
                    "latency": 2, "failures_requested": k,
                    "ovl": (lambda kk: lambda h0: _merge(ovl_gap(T, h0, 1.15, 1.15),
                                                         ovl_failed_topups(T, h0, kk)))(k)})
    return cat, ex


def _merge(a, b):
    """Merge two overlays: non-default values of b win on its scenario columns."""
    o = a.copy()
    m = b[:, C.O_TOPUP_FAIL] > 0
    o[m, C.O_TOPUP_FAIL] = b[m, C.O_TOPUP_FAIL]
    return o


# ------------------------------------------------------------- execution
def run_scenario(base, panel, slip_e, slip_b, spec, h0, latency_hours, rules):
    """Execute one scenario from an anchor.

    C18 finite-horizon feasibility (SEAL-AMENDMENT-7, audit R1-B06): a finite
    scenario whose full duration does not fit after the requested anchor runs
    instead from the latest earlier entered state that can host it
    (h0_used = min(h0, T - horizon - 1)); both hours and actual coverage are
    returned, and incomplete runs never certify.
    """
    T = panel.shape[0]
    horizon = spec["horizon"]
    h0_used = h0
    if horizon is not None:
        h0_used = min(h0, T - horizon - 1)
        if h0_used < 1:
            raise ValueError(f"scenario {spec['name']}: horizon {horizon} does not fit the window")
    if spec.get("largest"):
        s_e = base.state_f[h0_used, C.S_SHORT_E] * panel[h0_used, C.P_PERP_E]
        s_b = base.state_f[h0_used, C.S_SHORT_B] * panel[h0_used, C.P_PERP_B]
        ovl = spec["ovl_largest"](h0_used, bool(s_e >= s_b))
    else:
        ovl = spec["ovl"](h0_used)
    lat = spec.get("latency", latency_hours)
    t_end = T if horizon is None else min(T, h0_used + 1 + horizon)
    res = RUN.run_stress(base, panel, slip_e, slip_b, h0_used, ovl, t_end=t_end,
                         latency_hours=lat, rules=rules)
    hours_sim = t_end - (h0_used + 1)
    complete = (horizon is None) or (hours_sim >= horizon)
    meta = {"h0_requested": int(h0), "h0_used": int(h0_used),
            "hours_simulated": int(hours_sim),
            "hours_required": (None if horizon is None else int(horizon)),
            "event_hours": spec.get("event_hours"),
            "coverage_complete": bool(complete)}
    return res, ovl, t_end, meta
