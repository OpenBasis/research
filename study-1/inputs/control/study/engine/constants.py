"""Single source of truth for every array index used across the engine.

Panel, overlay, state and stream layouts are frozen here; core.py, panel.py,
accounting.py, scenarios.py and the report layer all import from this module
and nowhere else. Changing an index here invalidates processed artifacts.
"""

# ---------------------------------------------------------------- panel columns (T x NPANEL float64)
P_SPOT_E = 0      # spot mark ETH (USD), close of hour bucket ending at t
P_SPOT_B = 1      # spot mark BTC
P_PERP_E = 2      # perp mark ETH = spot * (1 + premium)  (DESIGN §3.6)
P_PERP_B = 3      # perp mark BTC
P_FUND_E = 4      # hourly funding rate ETH paid at t (positive => shorts receive)
P_FUND_B = 5      # hourly funding rate BTC
P_STETH_G = 6     # per-hour ETH-unit growth from dated stETH APR (factor - 1)
P_AAVE_G = 7      # per-hour reserve growth from dated Aave APY (factor - 1)
P_OI_E = 8        # dated USD open interest ETH (as-of, stale-carried after feed end)
P_OI_B = 9        # dated USD open interest BTC
P_STALE = 10      # 1.0 if any required hourly input (spot/funding) missing at t
P_DEPTH_DAY = 11  # index into the depth-curve day tables (float-encoded int)
P_OI_STALE = 12   # 1.0 while OI/depth values are stale-carried (disclosure flag)
NPANEL = 13

# ---------------------------------------------------------------- depth tables
# slip_e, slip_b: (NDAYS, NNODES) median slippage fraction at the USD clip nodes
DEPTH_NODES = [0.0, 1000.0, 3000.0, 10000.0, 30000.0, 100000.0]
NNODES = 6

# ---------------------------------------------------------------- overlay columns (T x NOVERLAY float64)
O_PXMULT_E = 0    # price-level multiplier applied to ETH spot & perp marks (default 1)
O_PXMULT_B = 1    # same for BTC
O_LATENCY = 2     # route latency hours; <0 => use run-default latency
O_VENUE_DEAD = 3  # 1 while the perp venue is dead/outaged
O_RECOVERY = 4    # at the first hour where dead 1->0: fraction of frozen equity returned
O_USDC_PX = 5     # USDC price q (default 1.0; depeg scenarios)
O_FLOOR_MULT = 6  # multiplier on stETH & Aave growth (0 => zero floor yield)
O_COST_MULT = 7   # multiplier on all cost streams (fees, slippage, gas, spot cost)
O_TOPUP_FAIL = 8  # K > 0 at an hour ARMS a failure budget of K: the next K
                  # ATTEMPTED top-up landings fail and refund to reserve (gas
                  # already spent); the engine re-attempts naturally while the
                  # buffer is short. Attempt-aware (counts actual landings from
                  # the cloned state), per audit R2-B01 and DESIGN §8 ("first K
                  # top-up attempts after the shock fail").
NOVERLAY = 9

# ---------------------------------------------------------------- float state (NSF)
S_NAV = 0         # ledger NAV (Neumaier-compensated running sum)
S_NAVC = 1        # Neumaier compensation term
S_ETH_UNITS = 2   # spot ETH units (grow with stETH accrual)
S_BTC_UNITS = 3
S_SHORT_E = 4     # short perp size ETH, in units (positive number = short)
S_SHORT_B = 5
S_VENUE_EQ = 6    # venue account equity, USDC face
S_RESERVE = 7     # Aave reserve balance, USDC face
S_HWM = 8         # NAV high-water mark
S_FROZEN_EQ = 9   # venue equity frozen at outage start (USDC face, written down to 0 in NAV)
S_PEND0 = 10      # in-flight top-up amounts (ring, 4 slots)
S_PEND1 = 11
S_PEND2 = 12
S_PEND3 = 13
NSF = 14

# ---------------------------------------------------------------- int state (NSI)
SI_HALTED = 0
SI_REARM = 1      # consecutive fresh hours since halt
SI_STALE_RUN = 2  # consecutive stale hours
SI_DEAD = 3       # venue currently dead
SI_PENDH0 = 4     # landing hour per pending slot; -1 = empty
SI_PENDH1 = 5
SI_PENDH2 = 6
SI_PENDH3 = 7
SI_LIQ = 8        # liquidation event count
SI_TRIM = 9       # deleverage/trim event count (LB or margin-cap trims)
SI_TOPUP = 10     # top-up request count
SI_HALTS = 11     # halt event count
SI_FAIL_BUDGET = 12  # remaining top-up landings to FAIL (armed by O_TOPUP_FAIL;
                     # attempt-aware: decremented per ATTEMPTED landing — R2-B01)
SI_FAILS = 13     # actual failed-landing count (published per scenario)
NSI = 14

# ---------------------------------------------------------------- streams (T x NSTREAM)
ST_FUNDING = 0     # funding receipts/payments on shorts
ST_PRICE_SPOT = 1  # spot mark-to-market at held units
ST_PRICE_PERP = 2  # perp mark-to-market at held shorts (into venue equity)
ST_STETH = 3       # ETH floor accrual (unit growth valued at prior-hour mark)
ST_AAVE = 4        # reserve yield accrual
ST_FEE_PERP = 5    # perp taker fees (negative)
ST_FEE_SPOT = 6    # spot execution cost (negative)
ST_SLIP = 7        # perp slippage/impact (negative)
ST_GAS = 8         # route gas (negative)
ST_VENUE_EVENT = 9 # scenario-only: venue-death writedown/recovery, liquidation penalty
ST_DEPEG = 10      # scenario-only: USDC mark effects on USDC-denominated balances
NSTREAM = 11

STREAM_NAMES = [
    "funding", "price_spot", "price_perp", "steth_floor", "aave_reserve",
    "perp_fees", "spot_fees", "slippage", "gas", "venue_event", "depeg",
]

# report-level aggregation: spec stream "basis/hedge drift" = price_spot + price_perp
BASIS_COMPONENTS = (ST_PRICE_SPOT, ST_PRICE_PERP)

# ---------------------------------------------------------------- params vector (NPARAM)
# rules.py builds this from /frozen_rules/rules.json; core.py reads only this.
PR_N_TARGET = 0        # 0.45
PR_N_BAND = 1          # 0.05
PR_SPLIT_TARGET = 2    # 0.50
PR_SPLIT_BAND = 3      # 0.10
PR_K_OI = 4            # 0.01
PR_CLIP_USD = 5        # 100_000
PR_MAINT = 6           # 0.02
PR_TAIL_GAP = 7        # 0.15
PR_HEADROOM = 8        # 1.5
PR_TOPUP_PAD = 9       # 0.01
PR_TRIM_TRIG = 10      # 0.03
PR_MARGIN_CAP = 11     # 0.15
PR_LB_CAP = 12         # 0.40
PR_DD_HALT = 13        # 0.08
PR_REARM_H = 14        # 168
PR_DEADMAN_H = 15      # 2
PR_FEE_PERP = 16       # 4.5e-4  (fraction)
PR_FEE_SPOT = 17       # 1.0e-3
PR_GAS_LEG = 18        # 0.50
PR_ROUTE_LEGS = 19     # 3
PR_LIQ_PENALTY = 20    # 0.01
PR_LATENCY = 21        # run-default route latency hours (0 normal / 2 stressed)
PR_NAV0 = 22           # initial NAV for the run
PR_FUND_CUSHION = 23   # 0.005 — deployment funding cushion over r_req (C4/A7)
PR_SHORTFALL_TH = 24   # 0.95 — funding-shortfall deleverage threshold (C4/A4)
NPARAM = 25
