"""Synthetic micro-panels for hand-verifiable engine tests."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engine import constants as C  # noqa: E402
from engine import rules as R  # noqa: E402


def synth_panel(T, pe=2000.0, pb=40000.0, fund=1e-5, steth_g=4e-6, aave_g=6e-6,
                oi=5e9, slip_level=2e-4, prem=0.0, seed=None, vol=0.0):
    """Constant-input panel; optional lognormal-ish random walk via seed/vol."""
    panel = np.zeros((T, C.NPANEL))
    if seed is not None and vol > 0.0:
        rng = np.random.Generator(np.random.PCG64(seed))
        re_ = rng.normal(0.0, vol, T)
        rb_ = rng.normal(0.0, vol, T)
        pe_s = pe * np.cumprod(1.0 + np.concatenate([[0.0], re_[1:]]))
        pb_s = pb * np.cumprod(1.0 + np.concatenate([[0.0], rb_[1:]]))
    else:
        pe_s = np.full(T, pe)
        pb_s = np.full(T, pb)
    panel[:, C.P_SPOT_E] = pe_s
    panel[:, C.P_SPOT_B] = pb_s
    panel[:, C.P_PERP_E] = pe_s * (1.0 + prem)
    panel[:, C.P_PERP_B] = pb_s * (1.0 + prem)
    panel[:, C.P_FUND_E] = fund
    panel[:, C.P_FUND_B] = fund
    panel[:, C.P_STETH_G] = steth_g
    panel[:, C.P_AAVE_G] = aave_g
    panel[:, C.P_OI_E] = oi
    panel[:, C.P_OI_B] = oi
    panel[:, C.P_DEPTH_DAY] = 0.0
    slip = np.full((1, C.NNODES), slip_level)
    return panel, slip.copy(), slip.copy()


def params(nav0=2_000_000.0, latency=None, **overrides):
    rules = R.load_rules()
    p = R.params_vector(rules, nav0, latency)
    for k, v in overrides.items():
        p[getattr(C, k)] = v
    return p
