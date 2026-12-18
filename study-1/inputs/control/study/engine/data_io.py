"""Raw-artifact loaders. Read-only: normalize pinned raw files into frames.

Every loader returns data keyed by UTC timestamps exactly as dated in the raw
evidence; all as-of / availability-lag logic lives in panel.py (DESIGN §3.5),
never here.
"""
import datetime as dt
import functools
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "raw")
REGISTRY_PATH = os.path.join(ROOT, "data", "registry.yaml")


def _read_json(rel):
    with open(os.path.join(RAW, rel)) as f:
        return json.load(f)


@functools.lru_cache(maxsize=1)
def load_registry():
    """The configuration registry (DESIGN §3 rule 1, audit R1-M01): source
    files, hedgeability, survivorship and treatment flags CONTROL loading."""
    import yaml
    with open(REGISTRY_PATH) as f:
        return yaml.safe_load(f)


def registry_asset(coin):
    reg = load_registry()
    cfg = reg["assets"].get(coin)
    if cfg is None:
        raise KeyError(f"asset {coin} not in registry")
    return cfg


def load_funding(coin):
    """HL hourly funding: DataFrame[hour_epoch_s, rate, premium] (payment at hour).

    Source file is registry-driven."""
    d = _read_json(registry_asset(coin)["funding_source_file"])
    rows = [(int(r["time"] // 3600000) * 3600, float(r["fundingRate"]), float(r["premium"]))
            for r in d]
    df = pd.DataFrame(rows, columns=["hour_s", "rate", "premium"])
    df = df.drop_duplicates("hour_s", keep="first").sort_values("hour_s").reset_index(drop=True)
    return df


def load_coinbase(coin):
    """Spot hourly candles: DataFrame[bucket_start_s, open, close].

    Source file is registry-driven."""
    d = _read_json(registry_asset(coin)["spot_source_file"])
    df = pd.DataFrame(d, columns=["start_s", "low", "high", "open", "close", "vol"])
    df = df.drop_duplicates("start_s").sort_values("start_s").reset_index(drop=True)
    return df[["start_s", "open", "close"]].astype({"start_s": np.int64})


def load_hl_candles(coin):
    """Venue perp candles (validation overlap only)."""
    d = _read_json(f"hyperliquid/candles1h_{coin}.json")
    rows = [(int(r["t"] // 1000), float(r["c"])) for r in d]
    df = pd.DataFrame(rows, columns=["start_s", "close"])
    return df.drop_duplicates("start_s").sort_values("start_s").reset_index(drop=True)


def _date_s(iso):
    return int(dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def load_liquidity(coin):
    """Daily depth curve: DataFrame[day_s, mid_price, s0..s5] (slippage fractions).

    Trailing missing nodes are filled by linear extrapolation from the last two
    evidenced nodes (DESIGN C10); interior gaps interpolate linearly.
    """
    d = _read_json("hl_stats/liquidity_by_coin.json")["chart_data"][coin]
    nodes = [0.0, 1000.0, 3000.0, 10000.0, 30000.0, 100000.0]
    keys = ["median_slippage_0", "median_slippage_1000", "median_slippage_3000",
            "median_slippage_10000", "median_slippage_30000", "median_slippage_100000"]
    rows = []
    for r in d:
        vals = [r.get(k) for k in keys]
        v = [np.nan if x is None else float(x) for x in vals]
        arr = np.array(v)
        if np.all(np.isnan(arr)):
            continue
        # interior interpolation then trailing/leading extrapolation on node axis
        idx = np.arange(6)
        good = ~np.isnan(arr)
        if good.sum() == 1:
            arr[:] = arr[good][0]
        else:
            arr = np.interp(idx.astype(float), idx[good].astype(float), arr[good])
            g = np.where(good)[0]
            if g[-1] < 5:  # linear extrapolation beyond largest evidenced node
                i2, i1 = g[-1], g[-2]
                slope = (arr[i2] - arr[i1]) / (nodes[i2] - nodes[i1])
                for j in range(g[-1] + 1, 6):
                    arr[j] = arr[i2] + slope * (nodes[j] - nodes[i2])
            if g[0] > 0:
                arr[:g[0]] = arr[g[0]]
        rows.append([_date_s(r["time"]), float(r["mid_price"])] + [float(x) for x in arr])
    df = pd.DataFrame(rows, columns=["day_s", "mid_price", "s0", "s1", "s2", "s3", "s4", "s5"])
    return df.drop_duplicates("day_s").sort_values("day_s").reset_index(drop=True)


def load_oi():
    """Daily OI per coin in USD notional: dict coin -> DataFrame[day_s, oi_usd].

    The stats-CDN values are USD notional, not coin units — verified against
    known venue OI levels (e.g. BTC 2024-12-15 = 8.35e8 matches the ~$0.8-1.5B
    venue BTC OI of that period; coin-unit reading would imply $25B+). See
    DATA_APPENDIX.
    """
    d = _read_json("hl_stats/open_interest.json")["chart_data"]
    out = {}
    frame = pd.DataFrame(d)
    frame["day_s"] = frame["time"].map(_date_s)
    for coin, g in frame.groupby("coin"):
        out[coin] = (g[["day_s", "open_interest"]]
                     .rename(columns={"open_interest": "oi_usd"})
                     .drop_duplicates("day_s").sort_values("day_s").reset_index(drop=True))
    return out


def load_defillama(name):
    """Dated daily APY: DataFrame[ts_s, apy_frac] (fraction, e.g. 0.0228)."""
    return load_defillama_relpath(f"defillama/{name}.json")


def load_defillama_relpath(rel):
    d = _read_json(rel)["data"]
    rows = [(_date_s(r["timestamp"]), float(r["apy"]) / 100.0)
            for r in d if r.get("apy") is not None]
    df = pd.DataFrame(rows, columns=["ts_s", "apy"])
    return df.drop_duplicates("ts_s").sort_values("ts_s").reset_index(drop=True)


def load_fred_dtb3():
    """DTB3: DataFrame[day_s, disc] (discount rate as fraction)."""
    p = os.path.join(RAW, "fred", "DTB3.csv")
    df = pd.read_csv(p)
    df.columns = ["date", "disc"]
    df = df[df["disc"] != "."].copy()
    df["disc"] = pd.to_numeric(df["disc"], errors="coerce")
    df = df.dropna(subset=["disc"])  # market holidays publish empty values
    df["day_s"] = df["date"].map(
        lambda s: int(dt.datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp()))
    df["disc"] = df["disc"].astype(float) / 100.0
    return df[["day_s", "disc"]].sort_values("day_s").reset_index(drop=True)
