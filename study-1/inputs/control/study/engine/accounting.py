"""Independent revaluation and ledger reconciliation.

This module must NOT import core.py (enforced by test_independence): the
revaluation recomputes NAV from recorded balances and panel marks on its own,
and the ledger NAV is rebuilt from the posted stream matrix. The published
reconciliation is max |revaluation - ledger| over the run (DESIGN <= 1e-8 USD).
"""
import math

import numpy as np

from . import constants as C


def revaluation_nav(panel, ovl, state_f, t_start, t_end):
    """NAV_t from recorded end-of-hour balances x effective marks (fsum)."""
    out = np.empty(t_end - t_start, dtype=np.float64)
    for i, t in enumerate(range(t_start, t_end)):
        pe = panel[t, C.P_SPOT_E] * ovl[t, C.O_PXMULT_E]
        pb = panel[t, C.P_SPOT_B] * ovl[t, C.O_PXMULT_B]
        q = ovl[t, C.O_USDC_PX]
        sf = state_f[t]
        out[i] = math.fsum([
            sf[C.S_ETH_UNITS] * pe,
            sf[C.S_BTC_UNITS] * pb,
            sf[C.S_VENUE_EQ] * q,
            sf[C.S_RESERVE] * q,
            sf[C.S_PEND0] * q, sf[C.S_PEND1] * q, sf[C.S_PEND2] * q, sf[C.S_PEND3] * q,
        ])
    return out


def ledger_nav(streams, nav0, t_start, t_end):
    """NAV0 + running Neumaier sum of exact per-hour totals (fsum per row)."""
    out = np.empty(t_end - t_start, dtype=np.float64)
    s = float(nav0)
    c = 0.0
    for i, t in enumerate(range(t_start, t_end)):
        x = math.fsum(streams[t])
        tot = s + x
        if abs(s) >= abs(x):
            c += (s - tot) + x
        else:
            c += (x - tot) + s
        s = tot
        out[i] = s + c
    return out


def reconcile(panel, ovl, state_f, streams, nav0, t_start, t_end):
    """Return (max_abs_residual, reval_series, ledger_series)."""
    rv = revaluation_nav(panel, ovl, state_f, t_start, t_end)
    lg = ledger_nav(streams, nav0, t_start, t_end)
    resid = float(np.max(np.abs(rv - lg))) if len(rv) else 0.0
    return resid, rv, lg
