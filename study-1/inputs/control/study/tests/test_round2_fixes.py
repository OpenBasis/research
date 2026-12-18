"""Round-2 audit-fix tests: LB facing-state bound (R1-B01), in-flight netting
and credit-time cap (R1-B02), perp-notional conversion (R1-B03), Treasury
conversion (R1-B04), registry gates (R1-M01), horizon feasibility (R1-B06).
"""
import os

import numpy as np
import pytest

from util import synth_panel, params
from engine import constants as C
from engine import runner as RUN
from engine import scenarios as SC
from engine import panel as PB
from engine import data_io as D
from engine import accounting as ACC

PROC = os.path.join(os.path.dirname(__file__), "..", "..", "data", "processed")


def lb_excess_series(res, panel, ovl=None):
    """Recompute the facing-state LB excess per recorded hour (fresh hours)."""
    T = res.t_end
    out = np.zeros(T)
    for t in range(res.t_start, T):
        me = ovl[t, C.O_PXMULT_E] if ovl is not None else 1.0
        mb = ovl[t, C.O_PXMULT_B] if ovl is not None else 1.0
        qq = ovl[t, C.O_USDC_PX] if ovl is not None else 1.0
        sf = res.state_f[t]
        pe = panel[t, C.P_SPOT_E] * me
        pb = panel[t, C.P_SPOT_B] * mb
        ppe = panel[t, C.P_PERP_E] * me
        ppb = panel[t, C.P_PERP_B] * mb
        pend = sf[C.S_PEND0] + sf[C.S_PEND1] + sf[C.S_PEND2] + sf[C.S_PEND3]
        nav = sf[C.S_ETH_UNITS] * pe + sf[C.S_BTC_UNITS] * pb \
            + (sf[C.S_VENUE_EQ] + sf[C.S_RESERVE] + pend) * qq
        s_e = sf[C.S_SHORT_E] * ppe
        s_b = sf[C.S_SHORT_B] * ppb
        nd = abs(sf[C.S_ETH_UNITS] * pe - s_e) + abs(sf[C.S_BTC_UNITS] * pb - s_b)
        lb = sf[C.S_VENUE_EQ] * qq + nd + 0.5 * (s_e + s_b)
        if panel[t, C.P_STALE] == 0.0 and res.state_i[t, C.SI_STALE_RUN] == 0:
            out[t] = lb - 0.40 * nav
    return out


def test_lb_facing_state_bound_synthetic():
    """R1-B01: post-cost facing state satisfies LB <= 0.40 NAV to $0.01."""
    panel, se, sb = synth_panel(4000, seed=17, vol=0.012, fund=2e-5, prem=0.004)
    res = RUN.run(panel, se, sb, params())
    assert res.status == 0
    exc = lb_excess_series(res, panel)
    assert float(exc.max()) <= 0.01, f"LB excess {exc.max():.6f} at {exc.argmax()}"


@pytest.mark.skipif(not os.path.exists(os.path.join(PROC, "panel.npy")),
                    reason="processed panel not built")
def test_lb_facing_state_bound_real_base():
    panel, se, sb, _ = RUN.load_processed()
    res = RUN.run_base(2e6, panel=panel, slip_e=se, slip_b=sb)
    exc = lb_excess_series(res, panel)
    assert float(exc.max()) <= 0.01, f"LB excess {exc.max():.6f} at {exc.argmax()}"


def test_inflight_netting_no_duplicate_funding():
    """R1-B02: while a request is in flight, no duplicate request is sized."""
    T = 400
    panel, se, sb = synth_panel(T)
    panel[200:, C.P_SPOT_E] *= 1.12
    panel[200:, C.P_SPOT_B] *= 1.12
    panel[200:, C.P_PERP_E] *= 1.12
    panel[200:, C.P_PERP_B] *= 1.12
    res = RUN.run(panel, se, sb, params(latency=2))
    assert res.status == 0
    for t in range(195, 260):
        sf = res.state_f[t]
        pend = sf[C.S_PEND0] + sf[C.S_PEND1] + sf[C.S_PEND2] + sf[C.S_PEND3]
        s_usd = sf[C.S_SHORT_E] * panel[t, C.P_PERP_E] + sf[C.S_SHORT_B] * panel[t, C.P_PERP_B]
        nav = sf[C.S_NAV] + sf[C.S_NAVC]
        e_tgt = min(s_usd / 3.0 + 0.01 * s_usd, 0.15 * nav) if s_usd > 0 else 0.0
        # funded state (equity + in flight) never exceeds target + trim band
        assert sf[C.S_VENUE_EQ] + pend <= e_tgt + 0.02 * s_usd + 1.0, f"overfunded at {t}"


def test_credit_capped_at_posted_margin_cap():
    """R1-B02: a landing credit never lifts venue equity above the 15%-NAV cap;
    the excess returns to the reserve and principal is conserved."""
    T = 400
    panel, se, sb = synth_panel(T)
    # adverse gap triggers a large top-up; before it lands, prices REVERT so
    # the in-flight amount would overshoot the cap at landing
    panel[200:202, C.P_SPOT_E] = panel[199, C.P_SPOT_E] * 1.14
    panel[200:202, C.P_SPOT_B] = panel[199, C.P_SPOT_B] * 1.14
    panel[200:202, C.P_PERP_E] = panel[199, C.P_PERP_E] * 1.14
    panel[200:202, C.P_PERP_B] = panel[199, C.P_PERP_B] * 1.14
    res = RUN.run(panel, se, sb, params(latency=2))
    assert res.status == 0
    for t in range(200, 240):
        sf = res.state_f[t]
        nav = sf[C.S_NAV] + sf[C.S_NAVC]
        assert sf[C.S_VENUE_EQ] <= 0.15 * nav + 1.0, \
            f"venue equity above cap after landing at {t}"
    resid, _, _ = ACC.reconcile(panel, res.ovl, res.state_f, res.streams,
                                2e6, 0, res.t_end)
    assert resid <= 1e-8


def test_perp_notional_conversion_respects_caps():
    """R1-B03: with a positive perp premium, executed perp notional never
    exceeds the OI capacity cap (conversion must use the perp price)."""
    T = 300
    oi = 30_000_000.0  # 1% cap = $300k/asset < the $450k target at 2M
    panel, se, sb = synth_panel(T, oi=oi, prem=0.005)
    res = RUN.run(panel, se, sb, params())
    assert res.status == 0
    for t in range(20, T):
        for a, (us, up) in ((0, (C.S_SHORT_E, C.P_PERP_E)), (1, (C.S_SHORT_B, C.P_PERP_B))):
            n_perp = res.state_f[t, us] * panel[t, up]
            assert n_perp <= 0.01 * oi + 1.0, f"perp notional over cap at {t} asset {a}"


def test_dtb3_holding_period_compounding():
    """R1-B04: hourly growth compounds the bill's holding-period return."""
    d = 0.05
    hpr = 91.0 * d / (360.0 - 91.0 * d)
    g = PB.dtb3_to_hourly_growth(d)
    assert abs((1.0 + g) ** (91 * 24) - (1.0 + hpr)) < 1e-12
    eff = (1.0 + g) ** 8760 - 1.0
    assert abs(eff - ((1.0 + hpr) ** (365.0 / 91.0) - 1.0)) < 1e-12
    # the effective compounded return exceeds the simple BEY for d > 0
    assert eff > PB.dtb3_to_bey(d)
    assert PB.dtb3_to_hourly_growth(0.0) == 0.0


@pytest.mark.skipif(not os.path.exists(os.path.join(PROC, "panel.npy")),
                    reason="raw data required")
def test_registry_gates_control_loading(monkeypatch, tmp_path):
    """R1-M01: registry classifications change loading behavior."""
    import copy
    base_reg = D.load_registry()

    # (a) unauthorized stale-carry treatment -> panel build refuses
    reg_bad = copy.deepcopy(base_reg)
    reg_bad["venues"]["hyperliquid"]["series"]["depth_curves_daily"]["treatment"] = "none"
    monkeypatch.setattr(D, "load_registry", lambda: reg_bad)
    monkeypatch.setattr(PB, "PROC", str(tmp_path))
    with pytest.raises(ValueError, match="stale carry not authorized"):
        PB.build_panel(verbose=False)

    # (b) delisted benchmark -> excluded from outputs, recorded, not padded
    reg_del = copy.deepcopy(base_reg)
    reg_del["benchmarks"]["susde"]["survivorship"] = "delisted"
    monkeypatch.setattr(D, "load_registry", lambda: reg_del)
    PB.build_panel(verbose=False)
    assert not os.path.exists(os.path.join(str(tmp_path), "bench_susde_g.npy"))
    import json
    idx = json.load(open(os.path.join(str(tmp_path), "index.json")))
    ex = idx["registry"]["exclusions"]
    assert any(e["series"] == "susde" for e in ex)


def test_finite_horizon_substitution():
    """R1-B06: a finite scenario at a too-late anchor runs from the latest
    earlier state that hosts the full duration; coverage is complete."""
    T = 2000
    panel, se, sb = synth_panel(T, seed=21, vol=0.008, fund=2e-5)
    p = params()
    base = RUN.run(panel, se, sb, p)
    spec = {"name": "F4_test", "family": "F4", "horizon": 888, "event_hours": 720,
            "ovl": (lambda h0: SC.ovl_venue_death(T, h0, 720, 0.5))}
    from engine import rules as RL
    rules = RL.load_rules()
    res, ovl, t_end, meta = SC.run_scenario(base, panel, se, sb, spec,
                                            T - 100, 2, rules)
    assert meta["h0_requested"] == T - 100
    assert meta["h0_used"] == T - 889
    assert meta["hours_simulated"] == 888
    assert meta["coverage_complete"] is True
    # the recovery event actually occurs inside the simulated horizon
    assert res.state_f[meta["h0_used"] + 721, C.S_FROZEN_EQ] == 0.0
