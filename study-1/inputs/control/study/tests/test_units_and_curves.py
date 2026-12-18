"""Rate-convention and slippage-curve unit tests (DESIGN §4, C10)."""
import numpy as np

from util import synth_panel  # noqa: F401  (path bootstrap)
from engine import panel as P
from engine import core
from engine import constants as C
from engine import rules as R


def test_apy_decompound_roundtrip():
    for apy in (0.0, 0.01, 0.045, 0.20, 1.5):
        g = P.hourly_growth_from_apy(apy)
        assert abs((1.0 + g) ** 8760 - (1.0 + apy)) / (1.0 + apy) < 1e-12


def test_dtb3_bey_known_value():
    # d = 5% discount, 91d: BEY = 365*0.05/(360-91*0.05) = 0.0513...
    bey = P.dtb3_to_bey(0.05)
    assert abs(bey - 365 * 0.05 / (360 - 91 * 0.05)) < 1e-15
    assert P.dtb3_to_bey(0.0) == 0.0


def test_slippage_nodes_exact_and_monotone():
    tab = np.array([[1e-4, 2e-4, 3e-4, 5e-4, 8e-4, 15e-4]])
    nodes = C.DEPTH_NODES
    for j, n in enumerate(nodes):
        if n == 0.0:
            continue
        assert abs(core._slip_frac(tab, 0, n) - tab[0, j]) < 1e-18
    # monotone between nodes for a monotone curve
    xs = np.linspace(1.0, 100000.0, 500)
    vals = [core._slip_frac(tab, 0, x) for x in xs]
    assert all(b >= a - 1e-18 for a, b in zip(vals, vals[1:]))


def test_slippage_zero_and_extrapolation():
    tab = np.array([[1e-4, 2e-4, 3e-4, 5e-4, 8e-4, 15e-4]])
    assert core._slip_frac(tab, 0, 0.0) == 0.0
    # beyond $100k: last-segment slope (8e-4 -> 15e-4 over 70k)
    slope = (15e-4 - 8e-4) / 70000.0
    got = core._slip_frac(tab, 0, 200000.0)
    assert abs(got - (15e-4 + slope * 100000.0)) < 1e-15


def test_params_vector_matches_rules():
    rules = R.load_rules()
    p = R.params_vector(rules, 2e6)
    assert p[C.PR_N_TARGET] == 0.45
    assert p[C.PR_MAINT] == 0.02
    assert abs(p[C.PR_FEE_PERP] - 4.5e-4) < 1e-15
    assert p[C.PR_MARGIN_CAP] == 0.15
    assert p[C.PR_LB_CAP] == 0.40
    assert p[C.PR_NAV0] == 2e6
    assert p[C.PR_LATENCY] == 0.0
    p2 = R.params_vector(rules, 5e5, latency_hours=2)
    assert p2[C.PR_LATENCY] == 2.0
