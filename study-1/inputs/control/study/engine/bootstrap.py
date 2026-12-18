"""Funding-regime bootstrap (DESIGN C17): circular block bootstrap over the
JOINT hourly input row (funding, returns, premium, reserve/floor rates,
depth-day, OI, staleness). Each path re-runs the FULL policy engine at the
operating point; nothing is re-selected per path.
"""
import numpy as np

from . import constants as C
from . import runner as RUN


def block_indices(T, block, rng):
    """Circular block bootstrap index sequence of length T."""
    n_blocks = (T + block - 1) // block
    starts = rng.integers(0, T, size=n_blocks)
    idx = np.empty(n_blocks * block, dtype=np.int64)
    for i, s in enumerate(starts):
        idx[i * block:(i + 1) * block] = (s + np.arange(block)) % T
    return idx[:T]


def resample_panel(panel, idx):
    """Build a path panel: prices rebuilt from resampled returns (anchored at
    the base initial marks); the mandate's joint tuple (funding, returns,
    premium, reserve/floor rates, depth-day, staleness) taken from the sampled
    source hour. The OI/capacity series stays CHRONOLOGICAL (C17 as amended:
    venue capacity is an adoption trajectory, not a stationary regime
    variable). Hour 0 keeps the base row (t=0 has no return)."""
    T = panel.shape[0]
    out = panel[idx].copy()
    out[:, C.P_OI_E] = panel[:, C.P_OI_E]
    out[:, C.P_OI_B] = panel[:, C.P_OI_B]
    out[:, C.P_OI_STALE] = panel[:, C.P_OI_STALE]
    for pcol, ppcol in ((C.P_SPOT_E, C.P_PERP_E), (C.P_SPOT_B, C.P_PERP_B)):
        base_p = panel[:, pcol]
        rets = np.ones(T)
        valid = idx[1:] > 0
        rets[1:][valid] = base_p[idx[1:][valid]] / base_p[idx[1:][valid] - 1]
        # sampled hour 0 (no predecessor): unit return
        prices = base_p[0] * np.cumprod(rets)
        prem = panel[idx, ppcol] / panel[idx, pcol] - 1.0
        out[:, pcol] = prices
        out[:, ppcol] = prices * (1.0 + prem)
    return out


def run_bootstrap(panel, slip_e, slip_b, rules, nav0, n_paths, block, seed,
                  aave_growth=None):
    """Returns dict of per-path arrays: strategy APY, floor APY (paired),
    liquidation counts, halt counts, final NAV, engine status."""
    from . import metrics as M
    T = panel.shape[0]
    children = np.random.SeedSequence(seed).spawn(n_paths)
    apy = np.empty(n_paths)
    apy_floor = np.empty(n_paths)
    liq = np.zeros(n_paths, dtype=np.int64)
    halts = np.zeros(n_paths, dtype=np.int64)
    status = np.zeros(n_paths, dtype=np.int64)
    finals = np.empty(n_paths)
    if aave_growth is None:
        aave_growth = panel[:, C.P_AAVE_G]
    from . import rules as RL
    params = RL.params_vector(rules, nav0)
    for i in range(n_paths):
        rng = np.random.Generator(np.random.PCG64(children[i]))
        idx = block_indices(T, block, rng)
        pp = resample_panel(panel, idx)
        res = RUN.run(pp, slip_e, slip_b, params, record=0)
        fn = res.final_nav()
        finals[i] = fn
        apy[i] = M.apy_geometric(nav0, fn, T)
        liq[i] = res.final_i[C.SI_LIQ]
        halts[i] = res.final_i[C.SI_HALTS]
        status[i] = res.status
        # paired no-trade floor on the SAME resampled hours
        g = aave_growth[idx]
        log_tot = float(np.sum(np.log1p(g)))
        apy_floor[i] = float(np.expm1(log_tot * 8760.0 / T))
    return {"apy": apy, "apy_floor": apy_floor, "liq": liq, "halts": halts,
            "status": status, "final_nav": finals}
