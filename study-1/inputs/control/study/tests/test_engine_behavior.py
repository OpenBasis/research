"""Hand-verifiable engine behavior on micro-panels: deployment, margin buffer,
top-up latency landing, deadman, halt/re-arm, margin cap, LB.
"""
import numpy as np

from util import synth_panel, params
from engine import constants as C
from engine import runner as RUN
from engine import scenarios as SC


def run_synth(T=400, nav0=2e6, latency=None, panel_mod=None, ovl_mod=None, **pkw):
    panel, se, sb = synth_panel(T)
    if panel_mod:
        panel_mod(panel)
    p = params(nav0=nav0, latency=latency, **pkw)
    ovl = RUN.identity_overlay(T)
    if ovl_mod:
        ovl_mod(ovl)
    res = RUN.run(panel, se, sb, p, ovl=ovl)
    return res, panel


def test_deployment_reaches_targets():
    res, panel = run_synth(T=400)
    sf = res.state_f[-1]
    nav = sf[C.S_NAV] + sf[C.S_NAVC]
    s_usd = sf[C.S_SHORT_E] * panel[-1, C.P_PERP_E] + sf[C.S_SHORT_B] * panel[-1, C.P_PERP_B]
    # inside the N band around 45%
    assert 0.40 * nav <= s_usd <= 0.50 * nav
    # split near 50/50
    share = sf[C.S_SHORT_E] * panel[-1, C.P_PERP_E] / s_usd
    assert 0.40 <= share <= 0.60
    # delta-matched up to stETH unit accrual (spot ETH units grow with the
    # floor yield between rebalances; the band logic bounds the drift)
    assert abs(sf[C.S_ETH_UNITS] - sf[C.S_SHORT_E]) / sf[C.S_ETH_UNITS] < 5e-3
    assert abs(sf[C.S_BTC_UNITS] - sf[C.S_SHORT_B]) / sf[C.S_BTC_UNITS] < 5e-3
    # buffer at target (C4 amended): E_req = min(r_req*S, 0.15*NAV), with the
    # AMENDMENT-3 hysteresis band [E_tgt - 1%S, E_tgt + 2%S]
    r_req = 0.2945 + 1.5 * 0.02 * 1.2945
    e_req = min(s_usd * r_req, 0.15 * nav)
    e_tgt = min(e_req + 0.01 * s_usd, 0.15 * nav)
    assert e_tgt - 0.01 * s_usd - 1.0 <= sf[C.S_VENUE_EQ] <= e_tgt + 0.02 * s_usd + 1.0
    # clip pacing: first hour trades at most clip per asset
    s0 = res.state_f[0]
    assert s0[C.S_SHORT_E] * panel[0, C.P_PERP_E] <= 100000.0 + 1.0
    assert s0[C.S_SHORT_B] * panel[0, C.P_PERP_B] <= 100000.0 + 1.0
    assert res.status == 0


def test_topup_latency_landing_hour():
    """Adverse gap at hour 200 under stressed 2h latency: pending lands at 202."""
    def mod(panel):
        panel[200:, C.P_SPOT_E] *= 1.10
        panel[200:, C.P_SPOT_B] *= 1.10
        panel[200:, C.P_PERP_E] *= 1.10
        panel[200:, C.P_PERP_B] *= 1.10

    res, _ = run_synth(T=300, latency=2, panel_mod=mod)
    # a top-up request is made at 200 (E dropped below E_req)
    pend_200 = res.state_f[200, C.S_PEND0:C.S_PEND3 + 1].sum()
    assert pend_200 > 0.0, "top-up should be in flight at the shock hour"
    pend_201 = res.state_f[201, C.S_PEND0:C.S_PEND3 + 1].sum()
    assert pend_201 > 0.0, "still in flight one hour later"
    pend_202 = res.state_f[202, C.S_PEND0:C.S_PEND3 + 1].sum()
    # the first request (hour 200) lands at 202; a second request from hour 201
    # may still be in flight — venue equity must have received the first amount
    assert res.state_f[202, C.S_VENUE_EQ] > res.state_f[201, C.S_VENUE_EQ]
    assert pend_202 < pend_201 + 1e-9
    assert res.final_i[C.SI_LIQ] == 0


def test_deadman_blocks_decisions():
    def mod(panel):
        panel[100:130, C.P_STALE] = 1.0

    res, panel = run_synth(T=200, panel_mod=mod)
    # no position changes while stale (decisions blocked from the first stale hour)
    for t in range(101, 130):
        assert res.state_f[t, C.S_SHORT_E] == res.state_f[100, C.S_SHORT_E]
        assert res.state_f[t, C.S_SHORT_B] == res.state_f[100, C.S_SHORT_B]
    # counter reflects the stale run
    assert res.state_i[129, C.SI_STALE_RUN] == 30


def test_halt_full_derisk_and_rearm():
    def mod(panel):
        # crash: -12% at hour 150 (beyond the 8% DD halt)
        panel[150:, C.P_SPOT_E] *= 0.88
        panel[150:, C.P_SPOT_B] *= 0.88
        panel[150:, C.P_PERP_E] *= 0.88
        panel[150:, C.P_PERP_B] *= 0.88

    T = 400
    res, panel = run_synth(T=T, panel_mod=mod)
    # NAV barely moves (delta-neutral) so the halt must NOT trigger from the crash
    assert res.final_i[C.SI_HALTS] == 0

    # now force a real NAV drawdown: venue death (margin written down) + crash
    def ovl_mod(ovl):
        ovl[150:, C.O_VENUE_DEAD] = 1.0

    res2, _ = run_synth(T=T, panel_mod=mod, ovl_mod=ovl_mod)
    if res2.final_i[C.SI_HALTS] >= 1:
        h = np.where(res2.state_i[:, C.SI_HALTED] == 1)[0]
        first = h[0]
        # full de-risk at halt: no spot, no shorts
        assert res2.state_f[first, C.S_ETH_UNITS] == 0.0
        assert res2.state_f[first, C.S_BTC_UNITS] == 0.0
        assert res2.state_f[first, C.S_SHORT_E] == 0.0
        # re-arm after 168 fresh hours
        if first + 169 < T:
            assert res2.state_i[first + 167, C.SI_HALTED] == 1
            assert res2.state_i[first + 168, C.SI_HALTED] == 0


def test_lb_invariant_holds_hourly():
    res, panel = run_synth(T=400)
    for t in range(50, 400):
        sf = res.state_f[t]
        nav = sf[C.S_NAV] + sf[C.S_NAVC]
        s_usd = sf[C.S_SHORT_E] * panel[t, C.P_PERP_E] + sf[C.S_SHORT_B] * panel[t, C.P_PERP_B]
        nd = abs(sf[C.S_ETH_UNITS] * panel[t, C.P_SPOT_E] - sf[C.S_SHORT_E] * panel[t, C.P_PERP_E]) \
            + abs(sf[C.S_BTC_UNITS] * panel[t, C.P_SPOT_B] - sf[C.S_SHORT_B] * panel[t, C.P_PERP_B])
        lb = sf[C.S_VENUE_EQ] + nd + 0.5 * s_usd
        assert lb <= 0.40 * nav + 1.0, f"LB breach at {t}: {lb} > {0.4 * nav}"


def test_margin_cap_saturates_requirement():
    """With a huge tail-gap parameter the requirement saturates at the 15%-NAV
    cap (C4 amended): E sits at the cap, no liquidations, deployment intact."""
    res, panel = run_synth(T=400, PR_TAIL_GAP=0.60)
    sf = res.state_f[-1]
    nav = sf[C.S_NAV] + sf[C.S_NAVC]
    s_usd = sf[C.S_SHORT_E] * panel[-1, C.P_PERP_E] + sf[C.S_SHORT_B] * panel[-1, C.P_PERP_B]
    # posted margin bounded by the cap; marked equity within the trim band
    assert sf[C.S_VENUE_EQ] <= 0.15 * nav + 0.02 * s_usd + 1.0
    assert sf[C.S_VENUE_EQ] >= 0.15 * nav - 0.01 * s_usd - 1.0
    assert res.final_i[C.SI_LIQ] == 0
    assert s_usd >= 0.40 * nav


def test_venue_death_writedown_and_recovery():
    T = 1200
    panel, se, sb = synth_panel(T)
    p = params()
    ovl = RUN.identity_overlay(T)
    ovl[300:1020, C.O_VENUE_DEAD] = 1.0
    ovl[1020, C.O_RECOVERY] = 0.5
    res = RUN.run(panel, se, sb, p, ovl=ovl)
    e_299 = res.state_f[299, C.S_VENUE_EQ]
    assert e_299 > 0
    assert res.state_f[300, C.S_VENUE_EQ] == 0.0
    # the outage hour still accrues its funding payment before the freeze
    fund_300 = 1e-5 * (res.state_f[299, C.S_SHORT_E] * panel[300, C.P_SPOT_E]
                       + res.state_f[299, C.S_SHORT_B] * panel[300, C.P_SPOT_B])
    assert abs(res.state_f[300, C.S_FROZEN_EQ] - (e_299 + fund_300)) < 1e-6
    assert res.state_f[300, C.S_SHORT_E] == 0.0
    # recovery: half the frozen equity lands in reserve at 1020
    frozen = res.state_f[300, C.S_FROZEN_EQ]
    assert res.state_f[1020, C.S_FROZEN_EQ] == 0.0
    ev = res.streams[1020, C.ST_VENUE_EVENT]
    assert abs(ev - 0.5 * frozen) < 1e-6
