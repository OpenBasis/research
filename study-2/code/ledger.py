"""Independent reconstruction from marked closes, route trace and sparse fills.

Consumes the pinned Study 1 panel, overlay, float and integer layouts directly.
No simulator, sizing function, trade cost helper or engine ledger is imported.
The synthetic clock is absolute, so t > 0 accrues across cloned stress anchors.
Each transition starts from its recorded opening balances. A separate global
compensated ledger accumulates every posted cell without resetting at closes.
"""
import numpy as np
from numba import njit


ERRORS = (
    'engine_usd', 'ledger_usd', 'principal_usd', 'invalid_event_count',
    'units_usd', 'reward_labels_usd', 'unsupported_sale_usd',
    'gross_spot_usd', 'gross_perp_usd', 'spot_fee_usd', 'perp_fee_usd',
    'impact_usd', 'transfer_usd', 'slot_count', 'reserve_usd', 'venue_usd',
    'frozen_usd', 'void_usd', 'liquidation_usd', 'unmatched_execution_usd',
    'funding_stream_usd', 'spot_mark_stream_usd', 'perp_mark_stream_usd',
    'staking_stream_usd', 'reserve_stream_usd', 'perp_fee_stream_usd',
    'spot_fee_stream_usd', 'impact_stream_usd', 'gas_stream_usd',
    'venue_event_stream_usd', 'usdc_stream_usd',
)


@njit
def _impact(row, amount):
    nodes = (0., 1000., 3000., 10000., 30000., 100000.)
    j = 1
    while j < 5 and amount > nodes[j]:
        j += 1
    fraction = (amount - nodes[j-1]) / (nodes[j] - nodes[j-1])
    return amount * (row[j-1] + fraction * (row[j] - row[j-1]))


@njit
def _add(hi, lo, x):
    # Error-free TwoSum split of hi+x. Compensate across all postings.
    z = hi + x
    b = z - hi
    return z, lo + ((hi - (z-b)) + (x-b))


@njit
def _check(err, k, residual):
    if not np.isfinite(residual):
        raise ValueError('nonfinite reconstruction')
    err[k] = max(err[k], abs(residual))


@njit
def _walk(panel, ovl, slip_e, slip_b, params, beg, end, initial_f, initial_i,
          f, i, streams, tr, fills, w0, h0):
    rv = np.empty(end-beg)
    ledger = np.empty(end-beg)
    err = np.zeros(len(ERRORS))
    expected = np.empty(11)
    balances = np.empty(4)
    due = np.empty(4, dtype=np.int64)
    units = np.empty(4)
    liq_units = np.empty(2)
    opening = initial_f[0] + initial_f[1]
    net = 0.
    compensation = 0.
    k = 0
    for t in range(beg, end):
        old = initial_f if t == beg else f[t-1]
        counters = initial_i if t == beg else i[t-1]
        w = w0 if t == beg else tr[t-1, 0]
        h = h0 if t == beg else tr[t-1, 1]
        m = panel[t]
        z = ovl[t]
        pe, pb = m[0]*z[0], m[1]*z[1]
        fe, fb = m[2]*z[0], m[3]*z[1]
        q, cm = z[5], z[7]
        day = int(m[11])
        if day < 0 or day >= len(slip_e) or day >= len(slip_b):
            raise ValueError('invalid depth index')
        prices = (pe, pb, fe, fb)
        for a in range(4):
            units[a] = old[2+a]
            balances[a] = old[10+a]
            due[a] = counters[4+a]
        e, r, frozen = old[6], old[7], old[9]
        expected[:] = 0.
        if t > 0:
            y, v = panel[t-1], ovl[t-1]
            pe0, pb0 = y[0]*v[0], y[1]*v[1]
            fe0, fb0 = y[2]*v[0], y[3]*v[1]
            expected[10] = (e+r+balances[0]+balances[1]+balances[2]+balances[3])*(q-v[5])
            units[0] *= 1. + m[6]*z[6]
            earned = units[0] - old[2]
            w = max(0., w + earned)
            expected[3] = earned * pe0
            expected[1] = units[0]*(pe-pe0) + units[1]*(pb-pb0)
            if r > 0.:
                expected[4] = r * (m[7]*z[6]) * q
                r *= 1. + m[7]*z[6]
            if counters[3] == 0:
                cash = m[4]*units[2]*pe + m[5]*units[3]*pb
                expected[0] = cash * q
                expected[2] = (units[2]*(fe0-fe) + units[3]*(fb0-fb)) * q
                # Match actual arithmetic before testing a strict maintenance boundary.
                e += cash
                e += -(units[2]*fe-units[2]*fe0) - (units[3]*fb-units[3]*fb0)

        dead = z[3] > 0.
        voided = dead and counters[3] == 0
        for a in range(2):
            _check(err, 17, (tr[t,16+a] - (units[2+a] if voided else 0.))*prices[2+a])
        if voided:
            expected[9] = -e*q
            frozen, e, h = e, 0., 0.
            units[2], units[3] = 0., 0.
        elif not dead and counters[3] == 1:
            rec = max(0., frozen*z[4])
            r += rec
            expected[9] = rec*q
            frozen = 0.
        _check(err, 16, (f[t,9]-frozen)*q)
        _check(err, 3, i[t,3]-int(dead))

        # Rebuild route attempts from the opening due times and current venue.
        budget = int(z[8]) if z[8] > 0 else counters[12]
        failed = 0
        for j in range(4):
            credit, refund = 0., 0.
            if not dead and 0 <= due[j] <= t:
                amount = balances[j]
                balances[j] = 0.
                due[j] = -1
                if budget > 0:
                    budget -= 1
                    failed += 1
                else:
                    pending = balances[0]+balances[1]+balances[2]+balances[3]
                    n = units[0]*pe + units[1]*pb + (e+r+pending+amount)*q
                    credit = min(amount, max(0., params[11]*n-e))
                refund = amount-credit
                e += credit
                r += refund
            _check(err, 12, (tr[t,7+j]-credit)*q)
            _check(err, 12, (tr[t,11+j]-refund)*q)
        _check(err, 13, failed-tr[t,15])
        _check(err, 13, failed-(i[t,13]-counters[13]))
        _check(err, 13, budget-i[t,12])
        x = units[2]*fe + units[3]*fb
        liquidation = not dead and x > 0. and e < params[6]*x
        _check(err, 3, i[t,8]-counters[8]-int(liquidation))
        for a in range(2):
            liq_units[a] = units[2+a] if liquidation else 0.
        penalty = params[20]*x if liquidation else 0.
        expected[9] -= penalty*q

        # Model only the recorded principal instruction. No trade selection here.
        asked, withdrawal = tr[t,3], tr[t,4]
        if asked < 0. or withdrawal < 0. or (asked > 0. and withdrawal > 0.):
            err[3] += 1.
        _check(err, 13, i[t,10]-counters[10]-int(asked > 0.))
        latency = z[2] if z[2] >= 0. else params[21]
        instant, overflow = 0., 0.
        if asked > 0.:
            if latency <= 0.:
                instant = asked
            else:
                free = -1
                for j in range(4):
                    if due[j] < 0:
                        free = j
                        break
                if free < 0:
                    overflow = asked
                else:
                    balances[free] = asked
                    due[free] = t + int(latency)
        _check(err, 12, (instant-tr[t,5])*q)
        _check(err, 12, (overflow-tr[t,6])*q)
        for j in range(4):
            _check(err, 12, (balances[j]-f[t,10+j])*q)
            _check(err, 13, due[j]-i[t,4+j])
        gas = (int(asked > 0.)+int(withdrawal > 0.))*params[18]*params[19]*cm
        expected[8] = -gas*q
        e += instant-withdrawal-penalty
        r += withdrawal-asked+overflow-gas
        prior_buy = 0.
        while k < len(fills) and fills[k,0] == t:
            row = fills[k]
            k += 1
            purpose, a = int(row[1]), int(row[2])
            if purpose < 1 or purpose > 8 or a not in (0,1) or purpose != row[1] or a != row[2]:
                raise ValueError('invalid fill code')
            ds, dk = row[3], row[4]
            p, mp = prices[a], prices[2+a]
            spot, perp = abs(ds)*p, abs(dk)*mp
            if ds < 0.:
                _check(err, 6, max(0., row[5]-units[a]*p, (-ds-units[a])*p))
            if dk < 0.:
                _check(err, 19, max(0., -dk-units[a+2])*mp)
            if purpose <= 3:
                target = dk if dk >= 0. else -min(-dk,units[a])
                _check(err, 19, (ds-target)*p)
                if purpose != 1 and dk > 0.:
                    err[3] += 1.
            if purpose == 4 and (ds > 0. or dk != 0.):
                err[3] += 1.
            if purpose in (5,6) and (ds > 0. or dk > 0.):
                err[3] += 1.
            if purpose == 6:
                _check(err, 18, ds*p)
                liq_units[a] += dk
            if purpose in (7,8) and (a != 0 or ds != 0. or
                                    (purpose == 7 and dk > 0.) or (purpose == 8 and dk < 0.)):
                err[3] += 1.
            if m[10] > 0. and purpose != 6:
                err[3] += 1.
            depth = slip_e[day] if a == 0 else slip_b[day]
            impact = _impact(depth, perp)
            if a == 0 and purpose == 1 and dk > 0.:
                prior_buy += perp
            if purpose == 8:
                impact = _impact(depth, perp+prior_buy) - _impact(depth, prior_buy)
                if row[9] < 0.:
                    err[3] += 1.
            impact *= cm
            sc, pc = params[17]*spot*cm, params[16]*perp*cm
            _check(err, 7, spot-row[5])
            _check(err, 8, perp-row[6])
            _check(err, 9, sc-row[7])
            _check(err, 10, (pc-row[8])*q)
            _check(err, 11, (impact-row[9])*q)
            expected[5] -= pc*q
            expected[6] -= sc
            expected[7] -= impact*q
            e -= pc+impact
            r -= (ds*p+sc)/q

            # An ordinary close touches H only after ordinary shorts run out.
            # Of the reward inventory sell at least that paired portion, and
            # more only to the extent the gross sale exhausts principal.
            if a == 0:
                closed_h = 0.
                if purpose in (5,6,7):
                    closed_h = min(h, max(0., -dk))
                elif dk < 0.:
                    closed_h = max(0., -dk - (units[2]-h))
                if ds < 0.:
                    paired_reward = closed_h if purpose <= 3 else 0.
                    consumed = min(w, max(paired_reward, -ds-(units[0]-w), 0.))
                    w -= consumed
                h += (dk if purpose == 8 else 0.) - closed_h
            units[a] += ds
            units[2+a] += dk
            _check(err, 4, max(0., -units[a]*p, -units[2+a]*mp))

        for a in range(2):
            _check(err, 18, liq_units[a]*prices[2+a])
        for a in range(4):
            _check(err, 4, (units[a]-f[t,2+a])*prices[a])
        _check(err, 5, (w-tr[t,0])*pe)
        _check(err, 5, (h-tr[t,1])*fe)
        _check(err, 5, max(0., -tr[t,0], tr[t,0]-f[t,2])*pe)
        _check(err, 5, max(0., -tr[t,1], tr[t,1]-f[t,4])*fe)
        _check(err, 14, (r-f[t,7])*q)
        _check(err, 15, (e-f[t,6])*q)

        s, c = _add(0., 0., f[t,2]*pe)
        s, c = _add(s, c, f[t,3]*pb)
        for a in (6,7,10,11,12,13):
            s, c = _add(s, c, f[t,a]*q)
        for j in range(11):
            _check(err, 20+j, streams[t,j]-expected[j])
            net, compensation = _add(net, compensation, streams[t,j])
        rv[t-beg] = s+c
        ledger[t-beg] = opening + (net+compensation)
        _check(err, 0, (f[t,0]+f[t,1])-rv[t-beg])
        _check(err, 1, ledger[t-beg]-rv[t-beg])
    if k != len(fills):
        raise ValueError('out of range or unordered fills')
    _check(err, 2, ((f[end-1,0]+f[end-1,1])-opening) - (net+compensation))
    return rv, ledger, err


def reconcile(panel, ovl, slip_e, slip_b, params, beg, end, initial_f, initial_i,
              f, i, streams, tr, fills, initial_labels=None):
    """Use full-length arrays and only actual chronological fills for [beg,end).

    tr[0:3] = W,H,ticket at close. tr[3:7] = requested, withdrawn,
    immediate, overflow. tr[7:11] = credits. tr[11:15] = total refunds
    per slot. tr[15:18] = failed count, voided ETH, voided BTC.
    Fill columns are hour, purpose, asset, signed spot and short units, gross
    spot and perp dollars, spot fee USD, perp fee and slippage in face units.
    Purposes 1-8 denote ordinary, C4, C5 paired, C5 spot, halt, liquidation,
    forced ETH cover and reward short. Negative quantities denote reductions.
    Pass the anchor W,H explicitly on a clone, or populate tr[beg-1,:2].
    Returns two series on [beg,end) and a dictionary of absolute residuals.
    Compare both ledger maxima to 1e-8 and principal_usd to 1e-6 separately.
    """
    if not 0 <= beg < end or len(params) < 25 or len(initial_f) < 14 or len(initial_i) < 14:
        raise ValueError('invalid opening state or range')
    for x, cols in ((panel,13), (ovl,9), (f,14), (i,14), (streams,11), (tr,18)):
        if x.ndim != 2 or x.shape[0] < end or x.shape[1] < cols:
            raise ValueError('invalid full-length input dimensions')
    if fills.ndim != 2 or fills.shape[1] < 10 or min(slip_e.shape[1],slip_b.shape[1]) < 6:
        raise ValueError('invalid fills or impact dimensions')
    if initial_labels is None:
        initial_labels = tr[beg-1,:2] if beg else (0.,0.)
    rv, ledger, errors = _walk(panel, ovl, slip_e, slip_b, params, beg, end, initial_f,
                               initial_i, f, i, streams, tr, fills, *map(float,initial_labels))
    return rv, ledger, dict(zip(ERRORS, map(float,errors), strict=True))
