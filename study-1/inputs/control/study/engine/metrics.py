"""Estimand computations (DESIGN §10). Conventions:
- headline APY: geometric compounded annualized (NAV_end/NAV_start)^(8760/T)-1
- stream contributions: arithmetic annualized on mean NAV (stated in tables);
  the gap between the component sum and the geometric headline is compounding.
"""
import numpy as np

from . import constants as C

HOURS_PER_YEAR = 8760.0


def apy_geometric(nav_start, nav_end, hours):
    if hours <= 0 or nav_start <= 0:
        return np.nan
    return (nav_end / nav_start) ** (HOURS_PER_YEAR / hours) - 1.0


def apy_from_growth(growth_hourly):
    """Geometric APY of a floor series from per-hour growth factors-1 (NaN-free)."""
    g = np.asarray(growth_hourly, dtype=np.float64)
    log_total = np.sum(np.log1p(g))
    return float(np.expm1(log_total * HOURS_PER_YEAR / len(g))) if len(g) else np.nan


def stream_table(res, nav_series):
    """Per-stream totals ($) and arithmetic annualized contributions (frac of mean NAV)."""
    sl = slice(res.t_start, res.t_end)
    hours = res.t_end - res.t_start
    mean_nav = float(np.mean(nav_series))
    out = {}
    for k, name in enumerate(C.STREAM_NAMES):
        tot = float(np.sum(res.streams[sl, k]))
        out[name] = {"total_usd": tot,
                     "ann_contrib": tot / mean_nav * (HOURS_PER_YEAR / hours) if mean_nav > 0 else np.nan}
    basis_tot = sum(out[C.STREAM_NAMES[k]]["total_usd"] for k in C.BASIS_COMPONENTS)
    out["basis_hedge_drift"] = {"total_usd": basis_tot,
                                "ann_contrib": basis_tot / mean_nav * (HOURS_PER_YEAR / hours)}
    return out


def max_drawdown(nav_series):
    peak = -np.inf
    mdd = 0.0
    for v in nav_series:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1.0)
    return float(mdd)


def yearly_table(nav_series, hour_s, nav0):
    """Calendar-year geometric APY segments (partial years labeled by hours).

    The first segment starts from the initial capital nav0, so hour 0's entry
    costs are inside the first year rather than dropped (audit R1-B07).
    """
    years = ((hour_s.astype("datetime64[s]")).astype("datetime64[Y]")).astype(int) + 1970
    out = []
    for y in np.unique(years):
        m = years == y
        idx = np.where(m)[0]
        n0 = nav_series[idx[0] - 1] if idx[0] > 0 else float(nav0)
        n1 = nav_series[idx[-1]]
        out.append({"year": int(y), "hours": int(m.sum()),
                    "apy_geometric": apy_geometric(n0, n1, int(m.sum()))})
    return out


def regime_table(nav_series, regimes, t_start, nav0):
    """Regime-conditioned annualized net return from hourly NAV growth.

    Hour 0's return (nav[0]/nav0 - 1, carrying the initial execution costs) is
    attributed to hour 0's regime, so the hours sum to the full panel
    (audit R1-B07)."""
    names = {0: "crash", 1: "rally", 2: "chop_pos_funding", 3: "chop_neg_funding"}
    nav = np.asarray(nav_series)
    r = np.empty(len(nav))
    r[0] = nav[0] / float(nav0) - 1.0
    r[1:] = nav[1:] / nav[:-1] - 1.0
    reg = regimes[t_start:t_start + len(nav)]
    out = []
    for rid, name in names.items():
        m = reg == rid
        n = int(m.sum())
        if n == 0:
            out.append({"regime": name, "hours": 0, "apy_annualized": None})
            continue
        lg = float(np.sum(np.log1p(r[m])))
        out.append({"regime": name, "hours": n,
                    "apy_annualized": float(np.expm1(lg * HOURS_PER_YEAR / n))})
    return out
