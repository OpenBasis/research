from policy import *
from engine.core import _slip_frac
@njit
def run_engine(panel, ovl, slip_e, slip_b, params,
               state_f, state_i, t_start, t_end, fresh_init,
               out_streams, out_state_f, out_state_i, record, hedge, screen, labels, tr, tape, cursor):
    """Advance the book hour by hour over [t_start, t_end).

    state_f/state_i are mutated in place (entry state = end of t_start-1).
    Returns a status code: 0 ok, 1 NaN detected, 2 negative reserve.
    """
    sf = state_f
    si = state_i

    for t in range(t_start, t_end):
        r=tr[t]
        r[W],r[H],r[PENDING_ETH]=labels[0],labels[1],labels[2]
        transition=si[3] != int(ovl[t,3]>0.)
        if r[PENDING_ETH]>0.:
            r[STORED_Q]=r[PENDING_ETH]
            r[CURRENT_SIGNAL_ID]=((t-1)//24)*24+1
            if t%24==0:
                r[EXPIRED]=r[PENDING_ETH]
                r[PENDING_ETH]=0.
        if not np.isfinite(panel[t,8]) or not np.isfinite(panel[t,9]) or min(panel[t,8],panel[t,9])<0.:
            raise ValueError("unknown open interest")
        # ---------------- marks at t and t-1 (overlay price-level multipliers)
        pe = panel[t, C.P_SPOT_E] * ovl[t, C.O_PXMULT_E]
        pb = panel[t, C.P_SPOT_B] * ovl[t, C.O_PXMULT_B]
        ppe = panel[t, C.P_PERP_E] * ovl[t, C.O_PXMULT_E]
        ppb = panel[t, C.P_PERP_B] * ovl[t, C.O_PXMULT_B]
        if t > 0:
            pe0 = panel[t - 1, C.P_SPOT_E] * ovl[t - 1, C.O_PXMULT_E]
            pb0 = panel[t - 1, C.P_SPOT_B] * ovl[t - 1, C.O_PXMULT_B]
            ppe0 = panel[t - 1, C.P_PERP_E] * ovl[t - 1, C.O_PXMULT_E]
            ppb0 = panel[t - 1, C.P_PERP_B] * ovl[t - 1, C.O_PXMULT_B]
            q0 = ovl[t - 1, C.O_USDC_PX]
        else:
            pe0, pb0, ppe0, ppb0 = pe, pb, ppe, ppb
            q0 = ovl[t, C.O_USDC_PX]
        q = ovl[t, C.O_USDC_PX]
        cost_mult = ovl[t, C.O_COST_MULT]
        floor_mult = ovl[t, C.O_FLOOR_MULT]
        first_hour = (fresh_init == 1) and (t == t_start)

        # ---------------- streams for this hour
        st = out_streams[t]
        for k in range(C.NSTREAM):
            st[k] = 0.0

        # ---------------- staleness / deadman
        stale = panel[t, C.P_STALE] > 0.0
        if stale:
            si[C.SI_STALE_RUN] += 1
        else:
            si[C.SI_STALE_RUN] = 0
        deadman = si[C.SI_STALE_RUN] >= int(params[C.PR_DEADMAN_H])

        # ---------------- arm the attempt-aware failure budget (R2-B01)
        if ovl[t, C.O_TOPUP_FAIL] > 0.0:
            si[C.SI_FAIL_BUDGET] = int(ovl[t, C.O_TOPUP_FAIL])

        # ---------------- depeg mark on USDC balances at prior holdings
        dq = q - q0
        if dq != 0.0:
            bal = sf[C.S_VENUE_EQ] + sf[C.S_RESERVE] + sf[C.S_PEND0] + sf[C.S_PEND1] + sf[C.S_PEND2] + sf[C.S_PEND3]
            st[C.ST_DEPEG] += bal * dq

        # ---------------- accruals over (t-1, t] at prior balances
        if not first_hour:
            # funding on shorts (venue equity), base = spot mark at t
            if si[C.SI_DEAD] == 0 and (sf[C.S_SHORT_E] > 0.0 or sf[C.S_SHORT_B] > 0.0):
                f = panel[t, C.P_FUND_E] * sf[C.S_SHORT_E] * pe \
                    + panel[t, C.P_FUND_B] * sf[C.S_SHORT_B] * pb
                e_old = sf[C.S_VENUE_EQ]
                sf[C.S_VENUE_EQ] = e_old + f
                st[C.ST_FUNDING] += (sf[C.S_VENUE_EQ] - e_old) * q
            # stETH growth on ETH units, valued at prior mark
            g = panel[t, C.P_STETH_G] * floor_mult
            if g != 0.0 and sf[C.S_ETH_UNITS] > 0.0:
                u_old = sf[C.S_ETH_UNITS]
                u_new = u_old * (1.0 + g)
                sf[C.S_ETH_UNITS] = u_new
                st[C.ST_STETH] += u_new * pe0 - u_old * pe0
                if not np.isfinite(u_new) or u_new<0.:
                    raise ValueError("invalid accrued spot")
                r[W]=min(u_new,max(0.,r[W]+(u_new-u_old)))
            # Aave growth on reserve
            ga = panel[t, C.P_AAVE_G] * floor_mult
            if ga != 0.0 and sf[C.S_RESERVE] > 0.0:
                r_old = sf[C.S_RESERVE]
                sf[C.S_RESERVE] = r_old * (1.0 + ga)
                st[C.ST_AAVE] += (sf[C.S_RESERVE] - r_old) * q

            # ------------ mark-to-market at post-accrual units
            ue = sf[C.S_ETH_UNITS]
            ub = sf[C.S_BTC_UNITS]
            if ue > 0.0:
                st[C.ST_PRICE_SPOT] += ue * pe - ue * pe0
            if ub > 0.0:
                st[C.ST_PRICE_SPOT] += ub * pb - ub * pb0
            if si[C.SI_DEAD] == 0:
                se = sf[C.S_SHORT_E]
                sb = sf[C.S_SHORT_B]
                if se > 0.0 or sb > 0.0:
                    e_old = sf[C.S_VENUE_EQ]
                    dmtm = -(se * ppe - se * ppe0) - (sb * ppb - sb * ppb0)
                    sf[C.S_VENUE_EQ] = e_old + dmtm
                    st[C.ST_PRICE_PERP] += (sf[C.S_VENUE_EQ] - e_old) * q

        r[SIGNED_W_BEFORE]=r[W]-r[H]
        # ---------------- venue death / recovery transitions (overlay-driven)
        if ovl[t, C.O_VENUE_DEAD] > 0.0 and si[C.SI_DEAD] == 0:
            si[C.SI_DEAD] = 1
            r[VOID_ETH],r[VOID_BTC]=sf[4],sf[5]
            r[H]=0.
            cancel(r,1)
            # freeze equity (written down to 0 in NAV), void shorts at current mark
            e_old = sf[C.S_VENUE_EQ]
            sf[C.S_FROZEN_EQ] = e_old
            sf[C.S_VENUE_EQ] = 0.0
            st[C.ST_VENUE_EVENT] += (0.0 - e_old) * q
            sf[C.S_SHORT_E] = 0.0
            sf[C.S_SHORT_B] = 0.0
        elif ovl[t, C.O_VENUE_DEAD] == 0.0 and si[C.SI_DEAD] == 1:
            si[C.SI_DEAD] = 0
            rec = ovl[t, C.O_RECOVERY] * sf[C.S_FROZEN_EQ]
            sf[C.S_FROZEN_EQ] = 0.0
            if rec > 0.0:
                r_old = sf[C.S_RESERVE]
                sf[C.S_RESERVE] = r_old + rec
                st[C.ST_VENUE_EVENT] += (sf[C.S_RESERVE] - r_old) * q

        alive = si[C.SI_DEAD] == 0

        # ---------------- land due in-flight top-ups (venue must be alive)
        if alive:
            for slot in range(4):
                if si[C.SI_PENDH0 + slot] >= 0 and si[C.SI_PENDH0 + slot] <= t:
                    amt = sf[C.S_PEND0 + slot]
                    p_old = sf[C.S_PEND0 + slot]
                    sf[C.S_PEND0 + slot] = 0.0
                    si[C.SI_PENDH0 + slot] = -1
                    if si[C.SI_FAIL_BUDGET] > 0:
                        # failed ATTEMPTED landing (budget-counted, R2-B01):
                        # refund to reserve (gas already spent)
                        si[C.SI_FAIL_BUDGET] -= 1
                        si[C.SI_FAILS] += 1
                        r_old = sf[C.S_RESERVE]
                        sf[C.S_RESERVE] = r_old + amt
                        r[REFUND0+slot]=amt
                        r[FAILURES]+=1
                        st[C.ST_GAS] += (0.0 - p_old) * q + (sf[C.S_RESERVE] - r_old) * q
                    else:
                        # C4/A7 (R1-B02): the credit posts at most up to the
                        # 15%-NAV posted-margin cap measured at the landing
                        # hour; any excess returns to the reserve within the
                        # same transfer (principal conserved).
                        pend_rest = sf[C.S_PEND0] + sf[C.S_PEND1] + sf[C.S_PEND2] + sf[C.S_PEND3]
                        nav_land = sf[C.S_ETH_UNITS] * pe + sf[C.S_BTC_UNITS] * pb \
                            + (sf[C.S_VENUE_EQ] + sf[C.S_RESERVE] + pend_rest + amt) * q
                        cap_land = params[C.PR_MARGIN_CAP] * nav_land
                        allowed = cap_land - sf[C.S_VENUE_EQ]
                        if allowed < 0.0:
                            allowed = 0.0
                        credit = amt if amt < allowed else allowed
                        excess = amt - credit
                        r[CREDIT0+slot]=credit
                        r[REFUND0+slot]=excess
                        e_old = sf[C.S_VENUE_EQ]
                        sf[C.S_VENUE_EQ] = e_old + credit
                        st[C.ST_GAS] += (0.0 - p_old) * q + (sf[C.S_VENUE_EQ] - e_old) * q
                        if excess > 0.0:
                            r_old = sf[C.S_RESERVE]
                            sf[C.S_RESERVE] = r_old + excess
                            st[C.ST_GAS] += (sf[C.S_RESERVE] - r_old) * q

        # ---------------- liquidation check (C22)
        if alive:
            s_usd = sf[C.S_SHORT_E] * ppe + sf[C.S_SHORT_B] * ppb
            if s_usd > 0.0 and sf[C.S_VENUE_EQ] < params[C.PR_MAINT] * s_usd:
                si[C.SI_LIQ] += 1
                day = int(panel[t, C.P_DEPTH_DAY])
                log_shorts(tape,cursor,t,6,sf,ppe,ppb,slip_e,slip_b,day,params,cost_mult)
                r[H]=0.
                r[LIQ]=1.
                cancel(r,2)
                fee = params[C.PR_FEE_PERP] * s_usd * cost_mult
                sl = (_slip_frac(slip_e, day, sf[C.S_SHORT_E] * ppe) * sf[C.S_SHORT_E] * ppe
                      + _slip_frac(slip_b, day, sf[C.S_SHORT_B] * ppb) * sf[C.S_SHORT_B] * ppb) * cost_mult
                pen = params[C.PR_LIQ_PENALTY] * s_usd
                e_old = sf[C.S_VENUE_EQ]
                sf[C.S_VENUE_EQ] = e_old - fee
                st[C.ST_FEE_PERP] += (sf[C.S_VENUE_EQ] - e_old) * q
                e_old = sf[C.S_VENUE_EQ]
                sf[C.S_VENUE_EQ] = e_old - sl
                st[C.ST_SLIP] += (sf[C.S_VENUE_EQ] - e_old) * q
                e_old = sf[C.S_VENUE_EQ]
                sf[C.S_VENUE_EQ] = e_old - pen
                st[C.ST_VENUE_EVENT] += (sf[C.S_VENUE_EQ] - e_old) * q
                sf[C.S_SHORT_E] = 0.0
                sf[C.S_SHORT_B] = 0.0

        # ---------------- decision NAV
        pend = sf[C.S_PEND0] + sf[C.S_PEND1] + sf[C.S_PEND2] + sf[C.S_PEND3]
        nav = sf[C.S_ETH_UNITS] * pe + sf[C.S_BTC_UNITS] * pb \
            + (sf[C.S_VENUE_EQ] + sf[C.S_RESERVE] + pend) * q
        if nav != nav:  # NaN
            return 1

        lat = params[C.PR_LATENCY]
        if ovl[t, C.O_LATENCY] >= 0.0:
            lat = ovl[t, C.O_LATENCY]
        day = int(panel[t, C.P_DEPTH_DAY])
        r[DECISION]=nav
        r[CARRY]=panel[t,12]
        r[DELAY]=lat
        r[PRINCIPAL_BEFORE_ACTIONS]=backing(sf,r,pe)
        if r[PRINCIPAL_BEFORE_ACTIONS]>1e-8:
            cancel(r,7)
        if stale:
            r[STALE_DEFICIT]=max(0.,r[H]-r[W],sf[4]-sf[2])

        if not deadman and not stale:
            # ------------ re-arm counting (before the halt trigger, so the halt
            # hour itself does not count toward the 168 fresh hours)
            if si[C.SI_HALTED] == 1:
                si[C.SI_REARM] += 1
                if si[C.SI_REARM] >= int(params[C.PR_REARM_H]):
                    si[C.SI_HALTED] = 0
                    sf[C.S_HWM] = nav  # operator accepts new baseline (C6)
                    r[REARM]=1.
            # ------------ HWM / drawdown halt (C6: full de-risk)
            if nav > sf[C.S_HWM]:
                sf[C.S_HWM] = nav
            if si[C.SI_HALTED] == 0 and nav <= (1.0 - params[C.PR_DD_HALT]) * sf[C.S_HWM]:
                si[C.SI_HALTED] = 1
                si[C.SI_HALTS] += 1
                si[C.SI_REARM] = 0
                r[HALT]=1.
                cancel(r,3)
                log_shorts(tape,cursor,t,5,sf,ppe,ppb,slip_e,slip_b,day,params,cost_mult)
                r[W]=0.
                r[H]=0.
                # close shorts (taker)
                if alive:
                    s_usd = sf[C.S_SHORT_E] * ppe + sf[C.S_SHORT_B] * ppb
                    if s_usd > 0.0:
                        fee = params[C.PR_FEE_PERP] * s_usd * cost_mult
                        sl = (_slip_frac(slip_e, day, sf[C.S_SHORT_E] * ppe) * sf[C.S_SHORT_E] * ppe
                              + _slip_frac(slip_b, day, sf[C.S_SHORT_B] * ppb) * sf[C.S_SHORT_B] * ppb) * cost_mult
                        e_old = sf[C.S_VENUE_EQ]
                        sf[C.S_VENUE_EQ] = e_old - fee
                        st[C.ST_FEE_PERP] += (sf[C.S_VENUE_EQ] - e_old) * q
                        e_old = sf[C.S_VENUE_EQ]
                        sf[C.S_VENUE_EQ] = e_old - sl
                        st[C.ST_SLIP] += (sf[C.S_VENUE_EQ] - e_old) * q
                        sf[C.S_SHORT_E] = 0.0
                        sf[C.S_SHORT_B] = 0.0
                    # withdraw venue equity to reserve (one route op, gas)
                    if sf[C.S_VENUE_EQ] > 0.0:
                        e_old = sf[C.S_VENUE_EQ]
                        r_old = sf[C.S_RESERVE]
                        sf[C.S_RESERVE] = r_old + e_old
                        sf[C.S_VENUE_EQ] = 0.0
                        st[C.ST_GAS] += (0.0 - e_old) * q + (sf[C.S_RESERVE] - r_old) * q
                        r_old = sf[C.S_RESERVE]
                        sf[C.S_RESERVE] = r_old - params[C.PR_GAS_LEG] * params[C.PR_ROUTE_LEGS] * cost_mult
                        st[C.ST_GAS] += (sf[C.S_RESERVE] - r_old) * q
                        r[WITHDRAWAL]=e_old
                # sell all spot to reserve (spot cost C9)
                for a in range(2):
                    u = sf[C.S_ETH_UNITS] if a == 0 else sf[C.S_BTC_UNITS]
                    p = pe if a == 0 else pb
                    if u > 0.0:
                        notional = u * p
                        cost = params[C.PR_FEE_SPOT] * notional * cost_mult
                        logfill(tape,cursor,t,5,a,-u,0.,notional,0.,cost,0.,0.)
                        if a == 0:
                            sf[C.S_ETH_UNITS] = 0.0
                        else:
                            sf[C.S_BTC_UNITS] = 0.0
                        st[C.ST_FEE_SPOT] += (0.0 - notional)  # spot leg out of holdings
                        r_old = sf[C.S_RESERVE]
                        sf[C.S_RESERVE] = r_old + notional / q - cost / q
                        st[C.ST_FEE_SPOT] += (sf[C.S_RESERVE] - r_old) * q

            check_after_sale(sf,si,st,r,pe,pb,ppe,ppb,slip_e,slip_b,day,params,cost_mult,q,alive,hedge,t,tape,cursor)
            if r[COVER]>0.:
                nav=book(sf,pe,pb,ppe,ppb,q)[0]
            # ------------ planned notional for this hour (bands + capacity + clip)
            # The buffer rule (C4) must fund the notional the book will HOLD at
            # the end of this hour, so the plan is computed before the margin
            # evaluation and before any trade executes.
            plan_e = sf[C.S_SHORT_E] * ppe
            plan_b = sf[C.S_SHORT_B] * ppb
            want_e = plan_e
            want_b = plan_b
            if alive and si[C.SI_HALTED] == 0:
                s_e_usd = sf[C.S_SHORT_E] * ppe
                s_b_usd = sf[C.S_SHORT_B] * ppb
                s_usd = s_e_usd + s_b_usd
                frac = s_usd / nav
                tgt = params[C.PR_N_TARGET]
                band = params[C.PR_N_BAND]
                want_total = s_usd
                if frac < tgt - band or frac > tgt + band or s_usd == 0.0:
                    want_total = tgt * nav
                want_e = want_total * params[C.PR_SPLIT_TARGET]
                want_b = want_total - want_e
                if s_usd > 0.0:
                    share_e = s_e_usd / s_usd
                    if abs(share_e - params[C.PR_SPLIT_TARGET]) <= params[C.PR_SPLIT_BAND] \
                       and want_total == s_usd:
                        want_e = s_e_usd
                        want_b = s_b_usd
                cap_e = params[C.PR_K_OI] * panel[t, C.P_OI_E]
                cap_b = params[C.PR_K_OI] * panel[t, C.P_OI_B]
                r[RAW_E],r[RAW_B]=want_e,want_b
                if want_e > cap_e:
                    want_e = cap_e
                if want_b > cap_b:
                    want_b = cap_b
                clip = params[C.PR_CLIP_USD]
                d_e = want_e - s_e_usd
                if d_e > clip:
                    d_e = clip
                elif d_e < -clip:
                    d_e = -clip
                d_b = want_b - s_b_usd
                if d_b > clip:
                    d_b = clip
                elif d_b < -clip:
                    d_b = -clip
                plan_e = s_e_usd + d_e
                plan_b = s_b_usd + d_b
                r[WANT_E],r[WANT_B],r[PLAN_E],r[PLAN_B]=want_e,want_b,plan_e,plan_b

            # ------------ margin buffer maintenance (C4), alive & not halted
            if alive and si[C.SI_HALTED] == 0:
                s_plan = plan_e + plan_b
                s_usd = sf[C.S_SHORT_E] * ppe + sf[C.S_SHORT_B] * ppb
                if s_plan > 0.0:
                    # C4 (SEAL-AMENDMENT-2): E_req = min(r_req*S_plan, 0.15*NAV);
                    # the cap saturates the requirement (no short-trimming needed)
                    gap = params[C.PR_TAIL_GAP]
                    r_req = gap + params[C.PR_HEADROOM] * params[C.PR_MAINT] * (1.0 + gap)
                    cap = params[C.PR_MARGIN_CAP] * nav
                    e_req = s_plan * r_req
                    if e_req > cap:
                        e_req = cap
                    e_tgt = e_req + params[C.PR_TOPUP_PAD] * s_plan
                    if e_tgt > cap:
                        e_tgt = cap
                    # SEAL-AMENDMENT-5: trims reference max(planned, held) so
                    # margin is not withdrawn before unwind trades settle
                    s_ref = s_plan if s_plan > s_usd else s_usd
                    e_req_t = s_ref * r_req
                    if e_req_t > cap:
                        e_req_t = cap
                    e_tgt_t = e_req_t + params[C.PR_TOPUP_PAD] * s_ref
                    if e_tgt_t > cap:
                        e_tgt_t = cap
                    e = sf[C.S_VENUE_EQ]
                    pend_infl = sf[C.S_PEND0] + sf[C.S_PEND1] + sf[C.S_PEND2] + sf[C.S_PEND3]
                    # C4 trigger (AMENDMENT-2, restored by AMENDMENT-7): top-up
                    # when E + in-flight < E_req; sizing NETS in-flight funds so
                    # a request in transit is never re-funded (R1-B02)
                    if e + pend_infl < e_req:
                        # top-up from reserve via route (latency; gas per cycle)
                        need = e_tgt - e - pend_infl
                        gas = params[C.PR_GAS_LEG] * params[C.PR_ROUTE_LEGS] * cost_mult
                        avail = sf[C.S_RESERVE] - gas
                        amt = need if need < avail else avail
                        if amt > 0.0:
                            si[C.SI_TOPUP] += 1
                            r_old = sf[C.S_RESERVE]
                            sf[C.S_RESERVE] = r_old - amt
                            r[REQUEST]=amt
                            if lat <= 0.0:
                                e_old = sf[C.S_VENUE_EQ]
                                sf[C.S_VENUE_EQ] = e_old + amt
                                r[IMMEDIATE]=amt
                                st[C.ST_GAS] += (sf[C.S_RESERVE] - r_old) * q + (sf[C.S_VENUE_EQ] - e_old) * q
                            else:
                                slot = -1
                                for j in range(4):
                                    if si[C.SI_PENDH0 + j] < 0:
                                        slot = j
                                        break
                                if slot >= 0:
                                    p_old = sf[C.S_PEND0 + slot]
                                    sf[C.S_PEND0 + slot] = p_old + amt
                                    si[C.SI_PENDH0 + slot] = t + int(lat)
                                    st[C.ST_GAS] += (sf[C.S_RESERVE] - r_old) * q + (sf[C.S_PEND0 + slot] - p_old) * q
                                    r[REQUEST_SLOT]=slot+1
                                else:  # ring full: refund (counts as failed attempt)
                                    sf[C.S_RESERVE] = r_old
                                    r[OVERFLOW]=amt
                            r_old2 = sf[C.S_RESERVE]
                            sf[C.S_RESERVE] = r_old2 - gas
                            st[C.ST_GAS] += (sf[C.S_RESERVE] - r_old2) * q
                    elif e > e_tgt_t + (params[C.PR_TRIM_TRIG] - params[C.PR_TOPUP_PAD]) * s_ref:
                        # withdraw excess to reserve
                        excess = e - e_tgt_t
                        e_old = sf[C.S_VENUE_EQ]
                        r_old = sf[C.S_RESERVE]
                        sf[C.S_VENUE_EQ] = e_old - excess
                        sf[C.S_RESERVE] = r_old + excess
                        st[C.ST_GAS] += (sf[C.S_VENUE_EQ] - e_old) * q + (sf[C.S_RESERVE] - r_old) * q
                        r_old = sf[C.S_RESERVE]
                        sf[C.S_RESERVE] = r_old - params[C.PR_GAS_LEG] * params[C.PR_ROUTE_LEGS] * cost_mult
                        st[C.ST_GAS] += (sf[C.S_RESERVE] - r_old) * q
                        r[WITHDRAWAL]=excess

                    # SEAL-AMENDMENT-4: funding-shortfall deleverage — the
                    # buffer invariant applies to the HELD book. If equity plus
                    # in-flight top-ups cannot fund 95% of the requirement on
                    # the current shorts, trim (paired, no clip) to fundable size.
                    pend_now = sf[C.S_PEND0] + sf[C.S_PEND1] + sf[C.S_PEND2] + sf[C.S_PEND3]
                    e_eff = sf[C.S_VENUE_EQ] + pend_now
                    s_cur = sf[C.S_SHORT_E] * ppe + sf[C.S_SHORT_B] * ppb
                    e_req_cur = s_cur * r_req
                    if e_req_cur > cap:
                        e_req_cur = cap
                    if s_cur > 1.0 and e_eff < params[C.PR_SHORTFALL_TH] * e_req_cur:
                        r_fund_a4 = r_req + params[C.PR_FUND_CUSHION]
                        s_tgt = e_eff / r_fund_a4
                        red = s_cur - s_tgt
                        if red > 1.0:
                            si[C.SI_TRIM] += 1
                            fr = red / s_cur
                            paired(sf,st,fr,pe,pb,ppe,ppb,slip_e,slip_b,day,params,cost_mult,q,r,hedge,t,tape,cursor,2)
                            check_after_sale(sf,si,st,r,pe,pb,ppe,ppb,slip_e,slip_b,day,params,cost_mult,q,alive,hedge,t,tape,cursor)

            # ------------ rebalance execution (C1, C2, C12) using the plan
            # Decreases execute first (free funding), then increases, gated by
            # the funding constraint: post-trade venue equity must support the
            # buffer rule on the notional actually held (no unfunded shorts —
            # under stressed latency this defers deployment until funds land).
            if alive and si[C.SI_HALTED] == 0:
                clip = params[C.PR_CLIP_USD]
                gap = params[C.PR_TAIL_GAP]
                r_req = gap + params[C.PR_HEADROOM] * params[C.PR_MAINT] * (1.0 + gap)
                r_fund = r_req + params[C.PR_FUND_CUSHION]  # sealed cost cushion (C4/A7)
                for phase in range(2):
                    for a in range(2):
                        cur = sf[C.S_SHORT_E] * ppe if a == 0 else sf[C.S_SHORT_B] * ppb
                        want = want_e if a == 0 else want_b
                        d_usd = want - cur
                        if d_usd > clip:
                            d_usd = clip
                        elif d_usd < -clip:
                            d_usd = -clip
                        if (phase==0 and d_usd<0.) or (phase==1 and d_usd>0.):
                            r[BEFORE_ORDINARY_E+a]=want-cur
                            r[EXECUTION_D_USD_E+a]=d_usd
                            r[ORDINARY_CLIP_E+a]=int(abs(want-cur)>clip)
                        if phase == 0 and d_usd >= 0.0:
                            continue
                        if phase == 1 and d_usd <= 0.0:
                            continue
                        if abs(d_usd) < 1.0:  # ignore sub-dollar dust
                            continue
                        p = pe if a == 0 else pb
                        pp = ppe if a == 0 else ppb
                        tab = slip_e if a == 0 else slip_b
                        if d_usd > 0.0:
                            # funding room: E must cover min(r_fund*(S+inc), cap)
                            s_now = sf[C.S_SHORT_E] * ppe + sf[C.S_SHORT_B] * ppb
                            cap_m = params[C.PR_MARGIN_CAP] * nav
                            if sf[C.S_VENUE_EQ] >= cap_m - 1.0:
                                room = 1e18  # requirement saturated at the cap
                            else:
                                room = sf[C.S_VENUE_EQ] / r_fund - s_now
                            r[ROOM_E+a]=room
                            r[ORDINARY_ROOM_E+a]=int(room<d_usd)
                            if room < d_usd:
                                d_usd = room
                            if d_usd < 1.0:
                                continue
                            # increase: buy spot from reserve, open shorts.
                            # d_usd is a PERP notional increment: units convert
                            # at the perp price (R1-B03); the spot leg is
                            # funded/valued separately at the spot price.
                            du = d_usd / pp
                            n_spot = du * p
                            spot_cost = params[C.PR_FEE_SPOT] * n_spot * cost_mult
                            r[CASH_E+a]=sf[7]*q
                            r[ORDINARY_CASH_E+a]=int(sf[7]*q<n_spot+spot_cost)
                            if sf[C.S_RESERVE] * q < n_spot + spot_cost:
                                n_spot = sf[C.S_RESERVE] * q / (1.0 + params[C.PR_FEE_SPOT] * cost_mult)
                                du = n_spot / p
                                d_usd = du * pp
                                if d_usd < 1.0:
                                    continue
                                spot_cost = params[C.PR_FEE_SPOT] * n_spot * cost_mult
                            trial=sf
                            if screen:
                                r[SCREEN_E+a]=du*pp
                                du,n_spot,trial=screen_buy(sf,a,du,n_spot,d_usd,pe,pb,ppe,ppb,tab,day,params,cost_mult,q)
                                r[REFUSED_E+a]=r[SCREEN_E+a]-du*pp
                                if du<=0.:
                                    continue
                                spot_cost=params[17]*n_spot*cost_mult
                            # spot leg: reserve -> holdings (+cost)
                            u_old = sf[C.S_ETH_UNITS] if a == 0 else sf[C.S_BTC_UNITS]
                            u_new = u_old + du
                            if a == 0:
                                sf[C.S_ETH_UNITS] = u_new
                            else:
                                sf[C.S_BTC_UNITS] = u_new
                            st[C.ST_FEE_SPOT] += u_new * p - u_old * p
                            r_old = sf[C.S_RESERVE]
                            sf[C.S_RESERVE] = r_old - (n_spot + spot_cost) / q
                            st[C.ST_FEE_SPOT] += (sf[C.S_RESERVE] - r_old) * q
                            # perp leg: open du shorts (fee + slippage from venue equity)
                            n_perp = du * pp
                            fee = params[C.PR_FEE_PERP] * n_perp * cost_mult
                            sl = _slip_frac(tab, day, n_perp) * n_perp * cost_mult
                            if a == 0:
                                sf[C.S_SHORT_E] += du
                            else:
                                sf[C.S_SHORT_B] += du
                            e_old = sf[C.S_VENUE_EQ]
                            sf[C.S_VENUE_EQ] = e_old - fee
                            st[C.ST_FEE_PERP] += (sf[C.S_VENUE_EQ] - e_old) * q
                            e_old = sf[C.S_VENUE_EQ]
                            sf[C.S_VENUE_EQ] = e_old - sl
                            st[C.ST_SLIP] += (sf[C.S_VENUE_EQ] - e_old) * q
                            if screen:
                                for j in range(C.NSF):
                                    if sf[j]!=trial[j]:
                                        raise ValueError('screen trial divergence')
                            logfill(tape,cursor,t,1,a,du,du,n_spot,n_perp,spot_cost,fee,sl)
                            r[BUY_E+a]+=n_perp
                        else:
                            # decrease: close shorts, sell matching spot to reserve
                            du = (-d_usd) / pp
                            u_have = sf[C.S_SHORT_E] if a == 0 else sf[C.S_SHORT_B]
                            if du > u_have:
                                du = u_have
                            if du <= 0.0:
                                continue
                            n_perp = du * pp
                            fee = params[C.PR_FEE_PERP] * n_perp * cost_mult
                            sl = _slip_frac(tab, day, n_perp) * n_perp * cost_mult
                            sold=sale(sf,r,a,du,p,hedge,False)
                            if a == 0:
                                sf[C.S_SHORT_E] -= du
                            else:
                                sf[C.S_SHORT_B] -= du
                            e_old = sf[C.S_VENUE_EQ]
                            sf[C.S_VENUE_EQ] = e_old - fee
                            st[C.ST_FEE_PERP] += (sf[C.S_VENUE_EQ] - e_old) * q
                            e_old = sf[C.S_VENUE_EQ]
                            sf[C.S_VENUE_EQ] = e_old - sl
                            st[C.ST_SLIP] += (sf[C.S_VENUE_EQ] - e_old) * q
                            # spot leg: sell du units
                            n_spot = sold * p
                            cost = params[C.PR_FEE_SPOT] * n_spot * cost_mult
                            u_old = sf[C.S_ETH_UNITS] if a == 0 else sf[C.S_BTC_UNITS]
                            u_new = u_old - du
                            if u_new < 0.0:
                                u_new = 0.0
                            if a == 0:
                                sf[C.S_ETH_UNITS] = u_new
                            else:
                                sf[C.S_BTC_UNITS] = u_new
                            st[C.ST_FEE_SPOT] += u_new * p - u_old * p
                            r_old = sf[C.S_RESERVE]
                            sf[C.S_RESERVE] = r_old + (n_spot - cost) / q
                            st[C.ST_FEE_SPOT] += (sf[C.S_RESERVE] - r_old) * q
                            logfill(tape,cursor,t,1,a,-min(du,u_old),-du,n_spot,n_perp,cost,fee,sl)
                            r[SELL_E+a]+=n_perp
                            check_after_sale(sf,si,st,r,pe,pb,ppe,ppb,slip_e,slip_b,day,params,cost_mult,q,alive,hedge,t,tape,cursor)

            enforce(sf,si,st,r,pe,pb,ppe,ppb,slip_e,slip_b,day,params,cost_mult,q,alive,hedge,t,tape,cursor)
            if hedge and r[PENDING_ETH]>0. and alive and si[0]==0 and t%24!=0:
                attempt(t,sf,r,st,pe,pb,ppe,ppb,slip_e,day,params,cost_mult,q,panel[t,8],tape,cursor)
                if r[FILLED]>0.:
                    npass=r[PASSES]
                    enforce(sf,si,st,r,pe,pb,ppe,ppb,slip_e,slip_b,day,params,cost_mult,q,alive,hedge,t,tape,cursor)
                    r[POST_CUT]=r[PASSES]-npass
        # ---------------- ledger NAV update (Neumaier over this hour's streams)
        hour_sum = 0.0
        hc = 0.0
        for k in range(C.NSTREAM):
            x = st[k]
            s2 = hour_sum + x
            if abs(hour_sum) >= abs(x):
                hc += (hour_sum - s2) + x
            else:
                hc += (x - s2) + hour_sum
            hour_sum = s2
        x = hour_sum + hc
        s2 = sf[C.S_NAV] + x
        if abs(sf[C.S_NAV]) >= abs(x):
            sf[C.S_NAVC] += (sf[C.S_NAV] - s2) + x
        else:
            sf[C.S_NAVC] += (x - s2) + sf[C.S_NAV]
        sf[C.S_NAV] = s2

        if sf[C.S_RESERVE] < -1e-6:
            return 2

        # ---------------- record
        if record == 1:
            for k in range(C.NSF):
                out_state_f[t, k] = sf[k]
            for k in range(C.NSI):
                out_state_i[t, k] = si[k]
        r[RAW_BACKING_USD]=backing(sf,r,pe)
        if r[RAW_BACKING_USD]>1e-8:
            cancel(r,7)
        if hedge and t%24==0:
            signal(t,sf,si,r,stale,transition)
        labels[0],labels[1],labels[2]=r[W],r[H],r[PENDING_ETH]
        r[COMPLETE]=1.

    return 0
