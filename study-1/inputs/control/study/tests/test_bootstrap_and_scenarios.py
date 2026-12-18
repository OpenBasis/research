"""Bootstrap joint-alignment tests and scenario principal-conservation checks."""
import math

import numpy as np

from util import synth_panel, params
from engine import constants as C
from engine import runner as RUN
from engine import bootstrap as BS
from engine import scenarios as SC
from engine import accounting as ACC


def test_block_indices_reproducible_and_circular():
    rng1 = np.random.Generator(np.random.PCG64(np.random.SeedSequence(1)))
    rng2 = np.random.Generator(np.random.PCG64(np.random.SeedSequence(1)))
    i1 = BS.block_indices(1000, 168, rng1)
    i2 = BS.block_indices(1000, 168, rng2)
    assert np.array_equal(i1, i2)
    assert i1.min() >= 0 and i1.max() < 1000 and len(i1) == 1000


def test_resample_joint_alignment():
    """Funding and returns must come from the SAME source hours (joint rows)."""
    T = 500
    panel, _, _ = synth_panel(T, seed=11, vol=0.01)
    panel[:, C.P_FUND_E] = np.arange(T) * 1e-8  # funding encodes the source hour
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(2)))
    idx = BS.block_indices(T, 24, rng)
    pp = BS.resample_panel(panel, idx)
    # funding column identifies source rows exactly
    assert np.array_equal(pp[:, C.P_FUND_E], panel[idx, C.P_FUND_E])
    # returns joint with funding: price ratio at t equals source-hour ratio
    for t in range(1, 50):
        j = idx[t]
        if j > 0:
            want = panel[j, C.P_SPOT_E] / panel[j - 1, C.P_SPOT_E]
            got = pp[t, C.P_SPOT_E] / pp[t - 1, C.P_SPOT_E]
            assert abs(got / want - 1.0) < 1e-12
    # premium preserved from source hour
    prem_src = panel[idx, C.P_PERP_E] / panel[idx, C.P_SPOT_E] - 1.0
    prem_path = pp[:, C.P_PERP_E] / pp[:, C.P_SPOT_E] - 1.0
    assert np.max(np.abs(prem_src - prem_path)) < 1e-12
    # OI/capacity stays chronological (C17 as amended)
    assert np.array_equal(pp[:, C.P_OI_E], panel[:, C.P_OI_E])
    assert np.array_equal(pp[:, C.P_OI_B], panel[:, C.P_OI_B])


def test_identity_permutation_reproduces_base():
    T = 400
    panel, _, _ = synth_panel(T, seed=5, vol=0.008)
    idx = np.arange(T)
    pp = BS.resample_panel(panel, idx)
    assert np.allclose(pp[:, C.P_SPOT_E], panel[:, C.P_SPOT_E], rtol=1e-9)
    assert np.allclose(pp[:, C.P_PERP_B], panel[:, C.P_PERP_B], rtol=1e-9)


def _scenario_conservation(res, base_nav_h0):
    """|dNAV - sum(streams)| <= 1e-6 over the scenario horizon."""
    sl = slice(res.t_start, res.t_end)
    total = math.fsum(math.fsum(row) for row in res.streams[sl])
    end_nav = res.state_f[res.t_end - 1, C.S_NAV] + res.state_f[res.t_end - 1, C.S_NAVC]
    return abs((end_nav - base_nav_h0) - total)


def test_scenarios_conserve_principal():
    T = 2000
    panel, se, sb = synth_panel(T, seed=9, vol=0.01, fund=2e-5)
    p = params()
    base = RUN.run(panel, se, sb, p)
    assert base.status == 0
    h0 = 900
    base_nav_h0 = base.state_f[h0, C.S_NAV] + base.state_f[h0, C.S_NAVC]
    specs = [
        SC.ovl_gap(T, h0, 1.15, 1.15),
        SC.ovl_ramp(T, h0, 0.50),
        SC.ovl_venue_death(T, h0, 300, 0.5),
        SC.ovl_depeg(T, h0, 0.95, 300),
        SC.ovl_zero_floor(T, h0, 300),
    ]
    for ovl in specs:
        res = RUN.run_stress(base, panel, se, sb, h0, ovl, t_end=h0 + 500,
                             latency_hours=2)
        assert res.status == 0
        gap = _scenario_conservation(res, base_nav_h0)
        assert gap <= 1e-6, f"principal not conserved: {gap:.3e}"
        # liquidation flag consistency: flagged iff equity fell below maintenance
        if res.final_i[C.SI_LIQ] == 0:
            for t in range(res.t_start, res.t_end):
                s_usd = res.state_f[t, C.S_SHORT_E] * panel[t, C.P_PERP_E] * ovl[t, C.O_PXMULT_E] \
                    + res.state_f[t, C.S_SHORT_B] * panel[t, C.P_PERP_B] * ovl[t, C.O_PXMULT_B]
                if s_usd > 0 and res.state_i[t, C.SI_DEAD] == 0:
                    assert res.state_f[t, C.S_VENUE_EQ] >= 0.02 * s_usd - 1e-6


def test_scenario_reconciliation_holds_under_overlay():
    T = 1500
    panel, se, sb = synth_panel(T, seed=13, vol=0.012, fund=2e-5)
    p = params()
    base = RUN.run(panel, se, sb, p)
    h0 = 700
    ovl = SC.ovl_depeg(T, h0, 0.98, 300)
    res = RUN.run_stress(base, panel, se, sb, h0, ovl, t_end=h0 + 500, latency_hours=2)
    resid, _, _ = ACC.reconcile(panel, ovl, res.state_f, res.streams,
                                base.state_f[h0, C.S_NAV] + base.state_f[h0, C.S_NAVC],
                                res.t_start, res.t_end)
    assert resid <= 1e-8, f"scenario reconciliation residual {resid:.3e}"


def test_failed_topup_refunds_and_retries():
    T = 400
    panel, se, sb = synth_panel(T)
    panel[200:, C.P_SPOT_E] *= 1.12
    panel[200:, C.P_SPOT_B] *= 1.12
    panel[200:, C.P_PERP_E] *= 1.12
    panel[200:, C.P_PERP_B] *= 1.12
    p = params(latency=2)
    ovl = RUN.identity_overlay(T)
    ovl[202, C.O_TOPUP_FAIL] = 1.0  # arm a budget of one failed landing
    res = RUN.run(panel, se, sb, p, ovl=ovl)
    assert res.status == 0
    # the venue got no large credit at 202 (only funding accrual), but a retry
    # top-up landed by 204
    assert res.state_f[202, C.S_VENUE_EQ] - res.state_f[201, C.S_VENUE_EQ] < 100.0
    assert res.state_f[204, C.S_VENUE_EQ] - res.state_f[202, C.S_VENUE_EQ] > 1000.0
    assert res.final_i[C.SI_TOPUP] >= 2
    assert res.final_i[C.SI_FAILS] == 1


def test_failed_topups_attempt_aware_counts():
    """R2-B01: k requested failures produce EXACTLY k actual failed landings,
    counted per attempted landing under the netting-driven retry cadence, and
    x1 vs x2 paths genuinely differ."""
    import engine.scenarios as SC2
    T = 600
    results = {}
    for k in (1, 2):
        panel, se, sb = synth_panel(T)
        h0 = 300
        panel[h0 + 1:, C.P_SPOT_E] *= 1.15
        panel[h0 + 1:, C.P_SPOT_B] *= 1.15
        panel[h0 + 1:, C.P_PERP_E] *= 1.15
        panel[h0 + 1:, C.P_PERP_B] *= 1.15
        ovl = SC2.ovl_failed_topups(T, h0, k)
        res = RUN.run(panel, se, sb, params(latency=2), ovl=ovl)
        assert res.status == 0
        assert res.final_i[C.SI_FAILS] == k, \
            f"requested {k} failures, engine executed {res.final_i[C.SI_FAILS]}"
        results[k] = res
    # the two-failure path must differ from the one-failure path
    assert not np.array_equal(results[1].streams, results[2].streams)
    assert not np.array_equal(results[1].state_f, results[2].state_f)
    # failed landings are 2h apart under netting (retry requested at the failed
    # landing's hour, landing +2h) — verify no fixed-consecutive-hour assumption
    f2 = results[2]
    fail_hours = [t for t in range(T)
                  if f2.state_i[t, C.SI_FAILS] > (f2.state_i[t - 1, C.SI_FAILS] if t else 0)]
    assert len(fail_hours) == 2
    assert fail_hours[1] - fail_hours[0] == 2


def test_quantile_sum_bound_theorem():
    """Route composition (R2-B02): for ANY dependence, sum of per-leg
    q_{1-(1-p)/n} quantiles bounds q_p of the sum. Check on adversarially
    comonotone samples (worst case for quantile addition)."""
    rng = np.random.Generator(np.random.PCG64(7))
    x = np.sort(rng.exponential(1.0, 4000))
    # comonotone legs: all three equal to x (perfect positive dependence)
    total = 3.0 * x
    for p in (0.95, 0.99):
        pi = 1.0 - (1.0 - p) / 3.0
        bound = 3.0 * np.quantile(x, pi)
        actual = np.quantile(total, p)
        assert bound >= actual - 1e-12, f"bound {bound} < actual q{p} {actual}"
