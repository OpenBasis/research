"""Load /frozen_rules/rules.json and build the engine params vector."""
import json
import os

import numpy as np

from . import constants as C

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RULES_PATH = os.path.join(ROOT, "frozen_rules", "rules.json")


def load_rules():
    with open(RULES_PATH) as f:
        return json.load(f)


def params_vector(rules, nav0, latency_hours=None, ):
    """Build the float64 params vector core.py consumes.

    latency_hours: route latency default for the run (0 normal / 2 stressed);
    None uses the rules' normal latency.
    """
    p = np.zeros(C.NPARAM, dtype=np.float64)
    s = rules["sizing"]
    p[C.PR_N_TARGET] = s["short_notional_target_frac_nav"]
    p[C.PR_N_BAND] = s["short_notional_band_frac_nav"]
    p[C.PR_SPLIT_TARGET] = s["split_target_eth"]
    p[C.PR_SPLIT_BAND] = s["split_band"]
    cap = rules["capacity"]
    p[C.PR_K_OI] = cap["oi_frac_cap_k"]
    p[C.PR_CLIP_USD] = cap["clip_usd_per_asset_per_hour"]
    m = rules["margin_buffer"]
    p[C.PR_MAINT] = m["maintenance_frac"]
    p[C.PR_TAIL_GAP] = m["tail_gap_frac"]
    p[C.PR_HEADROOM] = m["headroom_mult"]
    p[C.PR_TOPUP_PAD] = m["topup_pad_frac_of_short"]
    p[C.PR_TRIM_TRIG] = m["trim_trigger_frac_of_short"]
    p[C.PR_MARGIN_CAP] = m["posted_margin_cap_frac_nav"]
    p[C.PR_FUND_CUSHION] = m["funding_cushion"]
    p[C.PR_SHORTFALL_TH] = m["shortfall_trim_threshold"]
    r = rules["risk"]
    p[C.PR_LB_CAP] = r["lb_cap_frac_nav"]
    p[C.PR_DD_HALT] = r["drawdown_halt_frac"]
    p[C.PR_REARM_H] = float(r["halt_rearm_fresh_hours"])
    p[C.PR_DEADMAN_H] = float(r["deadman_stale_hours"])
    c = rules["costs"]
    p[C.PR_FEE_PERP] = c["perp_taker_fee_bps"] * 1e-4
    p[C.PR_FEE_SPOT] = c["spot_cost_bps"] * 1e-4
    p[C.PR_GAS_LEG] = c["gas_usd_per_route_leg"]
    p[C.PR_ROUTE_LEGS] = float(c["route_legs_per_topup"])
    p[C.PR_LIQ_PENALTY] = c["liquidation_penalty_frac"]
    lat = rules["route_latency_hours"]["normal"] if latency_hours is None else latency_hours
    p[C.PR_LATENCY] = float(lat)
    p[C.PR_NAV0] = float(nav0)
    return p
