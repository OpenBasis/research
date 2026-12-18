"""Build the hourly master panel from pinned raw data.

Implements DESIGN §3.5 availability lags exactly:
- funding payment at hour t applies at t;
- spot mark_t = close of the Coinbase bucket (t-1h, t];
- daily snapshot with timestamp tau applies from the first hour boundary > tau;
- depth/OI/DTB3 dated day D applies from D+1 00:00 UTC;
- after the depth/OI feed end, last dated values are carried EXPLICITLY STALE
  (P_OI_STALE flag; disclosed, never borrowed from neighbors/future).

All transcendental de-compounding happens HERE (never in core.py).
"""
import json
import os

import numpy as np

from . import constants as C
from . import data_io as D

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PROC = os.path.join(ROOT, "data", "processed")

WINDOW_START_S = 1687478400  # 2023-06-23T00:00:00Z
HOUR = 3600
DAY = 86400
HOURS_PER_YEAR = 8760.0


def hourly_growth_from_apy(apy_frac):
    """(1+APY)^(1/8760) - 1, elementwise."""
    return np.power(1.0 + np.asarray(apy_frac, dtype=np.float64), 1.0 / HOURS_PER_YEAR) - 1.0


def dtb3_to_bey(disc_frac):
    """3M T-bill discount (360-day basis) -> bond-equivalent yield, 91-day tenor.

    BEY is a SIMPLE annualized yield (TreasuryDirect investment-yield
    definition); it must never be de-compounded as an effective APY."""
    d = np.asarray(disc_frac, dtype=np.float64)
    return 365.0 * d / (360.0 - 91.0 * d)


def dtb3_to_hourly_growth(disc_frac):
    """Per-hour growth from the bill's 91-day holding-period return
    (DESIGN §4 as amended by A7 / audit R1-B04):
    hpr = 91*d/(360 - 91*d) (the discount purchase-price return, = BEY*91/365);
    g = (1+hpr)^(1/(91*24)) - 1, so effective APY = (1+hpr)^(365/91) - 1."""
    d = np.asarray(disc_frac, dtype=np.float64)
    hpr = 91.0 * d / (360.0 - 91.0 * d)
    return np.power(1.0 + hpr, 1.0 / (91.0 * 24.0)) - 1.0


def _asof_apply_after(ts_arr, val_arr, hour_s):
    """Value with timestamp tau applies from first hour boundary > tau.

    Usable at hour t iff tau < t. Returns (values, has_value) aligned to hour_s.
    """
    if len(ts_arr) == 0:
        n = len(hour_s)
        return np.full(n, np.nan), np.zeros(n, dtype=bool)
    idx = np.searchsorted(ts_arr, hour_s, side="left") - 1
    has = idx >= 0
    vals = np.where(has, val_arr[np.clip(idx, 0, None)], np.nan)
    return vals, has


def _asof_daily_lag1(day_arr, val_arr, hour_s):
    """Dated day D applies from D+1 00:00 UTC (usable iff day_s <= t - 1d)."""
    if len(day_arr) == 0:
        n = len(hour_s)
        return np.full(n, np.nan), np.zeros(n, dtype=bool), np.full(n, -1, dtype=np.int64)
    idx = np.searchsorted(day_arr, hour_s - DAY, side="right") - 1
    has = idx >= 0
    vals = np.where(has, val_arr[np.clip(idx, 0, None)], np.nan)
    return vals, has, idx


def build_panel(verbose=True):
    os.makedirs(PROC, exist_ok=True)

    # ---- registry gates (R1-M01): classifications CONTROL loading
    reg = D.load_registry()
    for coin in ("ETH", "BTC"):
        cfg = reg["assets"][coin]
        if not cfg.get("hedgeable"):
            raise ValueError(f"registry: {coin} not hedgeable — policy requires a perp hedge")
        if cfg.get("survivorship") == "delisted":
            raise ValueError(f"registry: {coin} delisted — cannot run the sealed book")
    hl_series = reg["venues"]["hyperliquid"]["series"]
    for sname in ("depth_curves_daily", "open_interest_daily_usd"):
        if hl_series[sname].get("treatment") != "explicit_stale_carry_forward":
            raise ValueError(f"registry: stale carry not authorized for {sname} "
                             f"(treatment={hl_series[sname].get('treatment')!r})")
    aave_series = reg["venues"]["aave_v3_arbitrum"]["series"]

    fund_e, fund_b = D.load_funding("ETH"), D.load_funding("BTC")
    cb_e, cb_b = D.load_coinbase("ETH"), D.load_coinbase("BTC")
    liq_e, liq_b = D.load_liquidity("ETH"), D.load_liquidity("BTC")
    oi = D.load_oi()
    oi_e, oi_b = oi["ETH"], oi["BTC"]
    aave_native = D.load_defillama_relpath(aave_series["usdc_native_apy"]["source_file"])
    aave_usdce = D.load_defillama_relpath(aave_series["usdce_apy"]["source_file"])
    steth = D.load_defillama_relpath(reg["assets"]["ETH"]["floor_source_file"])

    # -------- window end: last complete hour common to funding and spot feeds
    end_s = min(int(fund_e["hour_s"].iloc[-1]), int(fund_b["hour_s"].iloc[-1]),
                int(cb_e["start_s"].iloc[-1]) + HOUR, int(cb_b["start_s"].iloc[-1]) + HOUR)
    T = (end_s - WINDOW_START_S) // HOUR + 1
    hour_s = WINDOW_START_S + HOUR * np.arange(T, dtype=np.int64)

    panel = np.zeros((T, C.NPANEL), dtype=np.float64)
    gaps = {}

    # -------- spot marks: close of bucket starting t-1h; gaps -> ffill + stale
    def spot_series(cb, label):
        m = dict(zip(cb["start_s"].to_numpy(), cb["close"].to_numpy()))
        out = np.empty(T)
        missing = np.zeros(T, dtype=bool)
        last = np.nan
        # seed with pre-window mark so hour 0 never lacks a value
        pre = cb[cb["start_s"] < WINDOW_START_S - HOUR]
        if len(pre):
            last = float(pre["close"].iloc[-1])
        for i in range(T):
            v = m.get(hour_s[i] - HOUR)
            if v is None:
                missing[i] = True
            else:
                last = float(v)
            out[i] = last
        gaps[f"spot_{label}_missing_hours"] = int(missing.sum())
        assert not np.isnan(out).any(), f"no spot mark available at window start for {label}"
        return out, missing

    spot_e, miss_se = spot_series(cb_e, "ETH")
    spot_b, miss_sb = spot_series(cb_b, "BTC")
    panel[:, C.P_SPOT_E] = spot_e
    panel[:, C.P_SPOT_B] = spot_b

    # -------- funding + premium (exact hour match; missing -> 0 rate, stale flag)
    def fund_series(fund, label):
        rm = dict(zip(fund["hour_s"].to_numpy(), fund["rate"].to_numpy()))
        pm = dict(zip(fund["hour_s"].to_numpy(), fund["premium"].to_numpy()))
        rate = np.zeros(T)
        prem = np.empty(T)
        missing = np.zeros(T, dtype=bool)
        # seed premium with last pre-window value
        pre = fund[fund["hour_s"] < WINDOW_START_S]
        lastp = float(pre["premium"].iloc[-1]) if len(pre) else 0.0
        for i in range(T):
            r = rm.get(hour_s[i])
            if r is None:
                missing[i] = True
                rate[i] = 0.0
            else:
                rate[i] = r
                lastp = pm[hour_s[i]]
            prem[i] = lastp
        gaps[f"funding_{label}_missing_hours"] = int(missing.sum())
        return rate, prem, missing

    rate_e, prem_e, miss_fe = fund_series(fund_e, "ETH")
    rate_b, prem_b, miss_fb = fund_series(fund_b, "BTC")
    panel[:, C.P_FUND_E] = rate_e
    panel[:, C.P_FUND_B] = rate_b
    panel[:, C.P_PERP_E] = spot_e * (1.0 + prem_e)   # DESIGN §3.6 reconstruction
    panel[:, C.P_PERP_B] = spot_b * (1.0 + prem_b)
    panel[:, C.P_STALE] = (miss_se | miss_sb | miss_fe | miss_fb).astype(np.float64)

    # -------- floor yields: stETH (APY->hourly growth), as-of apply-after
    sg, s_has = _asof_apply_after(steth["ts_s"].to_numpy(), hourly_growth_from_apy(steth["apy"].to_numpy()), hour_s)
    assert s_has.all(), "stETH series must cover the window start"
    panel[:, C.P_STETH_G] = sg

    # -------- Aave reserve: USDC.e until native's first applied hour (C19 + §3.5)
    an_ts = aave_native["ts_s"].to_numpy()
    an_g = hourly_growth_from_apy(aave_native["apy"].to_numpy())
    ae_ts = aave_usdce["ts_s"].to_numpy()
    ae_g = hourly_growth_from_apy(aave_usdce["apy"].to_numpy())
    gn, has_n = _asof_apply_after(an_ts, an_g, hour_s)
    ge, has_e_ = _asof_apply_after(ae_ts, ae_g, hour_s)
    assert has_e_.all(), "USDC.e series must cover the window start"
    panel[:, C.P_AAVE_G] = np.where(has_n, gn, ge)
    cutover_hour = int(hour_s[has_n][0]) if has_n.any() else -1

    # -------- depth curves: dated day D applies from D+1; stale-carry after end
    def depth_tables(liq):
        days = liq["day_s"].to_numpy()
        tab = liq[["s0", "s1", "s2", "s3", "s4", "s5"]].to_numpy(dtype=np.float64)
        mid = liq["mid_price"].to_numpy(dtype=np.float64)
        return days, tab, mid

    days_e, tab_e, mid_e = depth_tables(liq_e)
    days_b, tab_b, mid_b = depth_tables(liq_b)
    # depth day index aligned on ETH table (ETH/BTC day grids are the same CDN dates;
    # verified/asserted here)
    assert np.array_equal(days_e, days_b), "depth day grids differ between assets"
    _, has_d, didx = _asof_daily_lag1(days_e, days_e.astype(np.float64), hour_s)
    assert has_d.all(), "depth feed must cover the window start (starts 2023-06-13)"
    panel[:, C.P_DEPTH_DAY] = didx.astype(np.float64)
    depth_stale = hour_s > (days_e[-1] + 2 * DAY)  # beyond natural D+1 applicability

    # -------- OI: USD notional as-of (D+1, feed is USD — see data_io.load_oi);
    # stale-carry after feed end
    def oi_series(oidf, label):
        days = oidf["day_s"].to_numpy()
        usd = oidf["oi_usd"].to_numpy(dtype=np.float64)
        vals, has, _ = _asof_daily_lag1(days, usd, hour_s)
        assert has.all(), f"OI feed must cover window start ({label})"
        stale = hour_s > (days[-1] + 2 * DAY)
        return vals, stale

    oiu_e, oist_e = oi_series(oi_e, "ETH")
    oiu_b, oist_b = oi_series(oi_b, "BTC")
    panel[:, C.P_OI_E] = oiu_e
    panel[:, C.P_OI_B] = oiu_b
    panel[:, C.P_OI_STALE] = (depth_stale | oist_e | oist_b).astype(np.float64)

    # -------- regime classifier (C16), decision-time trailing features
    # extended pre-window marks for the 720h lookback
    def ext_marks(cb):
        m = dict(zip(cb["start_s"].to_numpy(), cb["close"].to_numpy()))
        ext = np.empty(T + 720)
        last = np.nan
        for i in range(T + 720):
            ts = WINDOW_START_S - 720 * HOUR + i * HOUR
            v = m.get(ts - HOUR)
            if v is not None:
                last = float(v)
            ext[i] = last
        # backfill any leading NaN with first valid
        if np.isnan(ext[0]):
            first = ext[~np.isnan(ext)][0]
            ext[np.isnan(ext)] = first
        return ext

    xe, xb = ext_marks(cb_e), ext_marks(cb_b)
    basket = 0.5 * (xe / xe[0]) + 0.5 * (xb / xb[0])
    r720 = basket[720:] / basket[:T] - 1.0
    favg = 0.5 * (rate_e + rate_b)
    f168 = np.empty(T)
    csum = np.concatenate([[0.0], np.cumsum(favg)])
    for i in range(T):
        lo = max(0, i - 167)
        f168[i] = (csum[i + 1] - csum[lo]) / (i + 1 - lo)
    regimes = np.where(r720 < -0.15, 0, np.where(r720 > 0.15, 1, np.where(f168 >= 0.0, 2, 3)))
    # 0=CRASH 1=RALLY 2=CHOP_POS_FUNDING 3=CHOP_NEG_FUNDING

    # -------- benchmarks (hourly growths aligned to grid; NaN = not yet dated)
    # -------- benchmarks: registry-driven (R1-M01) — survivorship excludes,
    # kind selects the conversion, source_file selects the artifact
    bench = {"steth_g": panel[:, C.P_STETH_G].copy(),
             "aave_g": panel[:, C.P_AAVE_G].copy()}
    registry_exclusions = []
    for bname, bcfg in reg["benchmarks"].items():
        if bcfg.get("derived"):
            continue
        if bcfg.get("survivorship") == "delisted":
            registry_exclusions.append(
                {"series": bname, "reason": "registry survivorship=delisted; excluded, not padded"})
            continue
        kind = bcfg["kind"]
        if kind == "fred_dtb3":
            fred = D.load_fred_dtb3()
            tb_g_vals = dtb3_to_hourly_growth(fred["disc"].to_numpy())
            tb, tb_has, _ = _asof_daily_lag1(fred["day_s"].to_numpy(), tb_g_vals, hour_s)
            bench["tbill_g"] = np.where(tb_has, tb, np.nan)
        elif kind == "defillama":
            if bname in ("steth",):
                continue  # already the panel's floor series
            s = D.load_defillama_relpath(bcfg["source_file"])
            v, has = _asof_apply_after(s["ts_s"].to_numpy(),
                                       hourly_growth_from_apy(s["apy"].to_numpy()), hour_s)
            bench[bname + "_g"] = np.where(has, v, np.nan)
        else:
            raise ValueError(f"registry: unknown benchmark kind {kind!r} for {bname}")

    # -------- persist (plain .npy files: deterministic bytes; no zip timestamps)
    np.save(os.path.join(PROC, "panel.npy"), panel)
    np.save(os.path.join(PROC, "slip_e.npy"), tab_e)
    np.save(os.path.join(PROC, "slip_b.npy"), tab_b)
    np.save(os.path.join(PROC, "depth_mid_e.npy"), mid_e)
    np.save(os.path.join(PROC, "depth_mid_b.npy"), mid_b)
    np.save(os.path.join(PROC, "regimes.npy"), regimes.astype(np.int64))
    for k, v in bench.items():
        np.save(os.path.join(PROC, f"bench_{k}.npy"), v)

    hl_ce, hl_cb = D.load_hl_candles("ETH"), D.load_hl_candles("BTC")

    def recon_err(hlc, perp):
        m = dict(zip(hlc["start_s"].to_numpy() + HOUR, hlc["close"].to_numpy()))
        errs = []
        for i in range(T):
            v = m.get(int(hour_s[i]))
            if v is not None and panel[i, C.P_STALE] == 0.0:
                errs.append((perp[i] - v) / v)
        e = np.array(errs)
        return {"n_overlap": len(e), "rmse_bps": float(np.sqrt(np.mean(e ** 2)) * 1e4) if len(e) else None,
                "max_abs_bps": float(np.max(np.abs(e)) * 1e4) if len(e) else None,
                "mean_bps": float(np.mean(e) * 1e4) if len(e) else None}

    index = {
        "window_start_s": int(WINDOW_START_S),
        "window_end_s": int(end_s),
        "T_hours": int(T),
        "window_start_iso": "2023-06-23T00:00:00Z",
        "window_end_iso": __import__("datetime").datetime.fromtimestamp(
            end_s, __import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gap_census": gaps,
        "stale_hours_total": int(panel[:, C.P_STALE].sum()),
        "aave_native_cutover_hour_s": cutover_hour,
        "depth_days": int(len(days_e)),
        "depth_last_dated_day_s": int(days_e[-1]),
        "depth_oi_stale_hours": int(panel[:, C.P_OI_STALE].sum()),
        "regime_hours": {"crash": int((regimes == 0).sum()), "rally": int((regimes == 1).sum()),
                         "chop_pos_funding": int((regimes == 2).sum()),
                         "chop_neg_funding": int((regimes == 3).sum())},
        "registry": {"consumed": True,
                     "gates": ["asset hedgeable/survivorship", "stale-carry treatment authorization",
                               "benchmark survivorship exclusion", "source files"],
                     "exclusions": registry_exclusions},
        "perp_reconstruction_validation": {
            "ETH": recon_err(hl_ce, panel[:, C.P_PERP_E]),
            "BTC": recon_err(hl_cb, panel[:, C.P_PERP_B]),
        },
    }
    with open(os.path.join(PROC, "index.json"), "w") as f:
        json.dump(index, f, sort_keys=True, indent=1)
        f.write("\n")
    if verbose:
        print(json.dumps(index, sort_keys=True, indent=1))
    return panel, index


if __name__ == "__main__":
    build_panel()
