"""Study 1. Run after the V1 tables exist.

python -B supplementary.py PATH_TO_RUN_ROOT NEW_OR_EMPTY_OUTPUT_DIR

Only a private, in-memory copy of run_engine receives observation writes.
Each observed run is paired with an untouched V1 call. Every comparison
uses identical starting balances and separate state and output buffers.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import math
import os
import sys
import tempfile
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path

os.environ['TZ'] = 'UTC'
for env in ('NUMBA_NUM_THREADS', 'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS',
            'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[env] = '1'

import numpy as np

CORE_SHA = '4126aad9ffe092b75eeee44f15bea8b9086bf51716f4c3c6858eb16ad106aa3a'
RESID = 1e-8
PRINCIPAL = 1e-6


def observer(source):
    """Append writes after original line numbers. No changes inside conditions,
    in expressions, or to inputs or state. Values on inactive branches are 0,
    with branch-specific flags. The core hash pins the exact insertion points.
    """
    if hashlib.sha256(source).hexdigest() != CORE_SHA:
        raise ValueError('Refusing to instrument a different core')
    src = source.decode('utf8').splitlines()
    writes, fields = {}, {}

    def add(line, indent, **entries):
        for name, expr in entries.items():
            size = 4 if name.startswith('slot_') else 2 if name.startswith('asset_') else 1
            base = len(fields)
            for i in range(size):
                field = name + (str(i) if size > 1 else '')
                if field in fields:
                    raise ValueError('Duplicate trace field ' + field)
                fields[field] = len(fields)
            index = str(base) + {1: '', 2: ' + a', 4: ' + slot'}[size]
            op = '+=' if expr.startswith('+') else '='
            writes.setdefault(line, []).append(
                ' ' * indent + f'observed[t - t_start, {index}] {op} {expr.lstrip("+")}')

    add(189, 8, reserve_before_land='sf[C.S_RESERVE]', venue_before_land='sf[C.S_VENUE_EQ]')
    add(196, 20, slot_amt='amt', slot_due='si[C.SI_PENDH0 + slot]')
    add(205, 24, slot_failed='amt')
    add(220, 24, slot_credit='credit', slot_excess='excess', slot_cap='cap_land',
        slot_equity='sf[C.S_VENUE_EQ]')
    add(227, 8, reserve_after_land='sf[C.S_RESERVE]', venue_after_land='sf[C.S_VENUE_EQ]')
    add(261, 8, decision_nav='nav', stale='stale', deadman='deadman')
    add(270, 20, rearmed='1')
    add(302, 24, halt_withdrawal='e_old')
    add(346, 16, planned='1', held0='s_e_usd', held1='s_b_usd', raw0='want_e',
        raw1='want_b', limit0='cap_e', limit1='cap_b')
    add(363, 16, want0='want_e', want1='want_b', plan0='plan_e', plan1='plan_b')
    add(391, 20, margin_req='e_req', margin_target='e_tgt', margin_cap='cap',
        inflight_net='pend_infl', equity='e', margin_raw='s_plan * r_req')
    add(400, 24, triggered='1', need='need', available='avail')
    add(404, 28, request='amt', gas='gas', reserve_before_request='r_old')
    add(407, 32, immediate='amt')
    add(419, 36, queued='amt', assigned_slot='slot', due='si[C.SI_PENDH0 + slot]')
    add(421, 36, overflow='amt')
    add(424, 28, reserve_after_request='sf[C.S_RESERVE]')
    add(435, 24, withdrawal='excess')
    add(456, 28, shortfall_red='red')
    # The increase phase re-reads holdings after reductions. For each phase,
    # capture its own current and clipped changes before the direction gate.
    add(476, 24, asset_delta='+(want - cur) if phase == 0 else 0.0',
        asset_up_delta='+(want - cur) if phase == 1 else 0.0',
        asset_down='+-d_usd if phase == 0 and d_usd < 0.0 else 0.0',
        asset_up='+d_usd if phase == 1 and d_usd > 0.0 else 0.0')
    add(481, 28, asset_dust='+d_usd')
    add(493, 28, asset_room='room', asset_room_checked='1',
        asset_cap_saturated='sf[C.S_VENUE_EQ] >= cap_m - 1.0')
    add(495, 28, asset_after_room='d_usd')
    add(504, 28, asset_pay='n_spot + spot_cost', asset_cash='sf[C.S_RESERVE] * q',
        asset_cash_checked='1')
    add(508, 32, asset_cash_limit='1', asset_affordable='d_usd')
    add(536, 28, asset_buy='n_perp', asset_spot_buy='n_spot', asset_buy_slip='sl')
    add(572, 28, asset_sell='n_perp', asset_spot_sell='n_spot', asset_sell_slip='sl')
    add(601, 20, lb_paired='+red', lb_paired_passes='+1')
    add(626, 20, lb_spot='+sn', lb_spot_passes='+1')
    add(655, 8, completed='1')
    # Use the same scalar helpers as V1. Dynamic code needs no disk cache.
    lines = []
    for line in range(77, 658):
        stmt = src[line - 1]
        if line == 79:
            stmt = stmt.replace('record):', 'record, observed):')
        lines.append(stmt)
        lines.extend(writes.get(line, []))
    text = '\n'.join(lines) + '\n'
    scope = {'C': C, '_slip_frac': core._slip_frac, '_paired_reduce': core._paired_reduce}
    exec(compile(text, '<study1_observer>', 'exec'), scope)
    return njit(fastmath=False, parallel=False, cache=False)(scope['run_engine']), fields, text


def json_out(name, obj):
    (OUT / name).write_text(json.dumps(obj, default=lambda x: x.item(),
                                       sort_keys=True, indent=2, allow_nan=False) + '\n')


def table(name, header):
    if name.endswith('.gz'):
        binary = stack.enter_context(gzip.GzipFile(filename='', fileobj=stack.enter_context(
            (OUT / name).open('wb')), mode='wb', compresslevel=4, mtime=0))
        file = stack.enter_context(io.TextIOWrapper(binary, encoding='utf8', newline=''))
    else:
        file = stack.enter_context((OUT / name).open('w', encoding='utf8', newline=''))
    writer = csv.writer(file, lineterminator='\n')
    fields = header.split()
    if len(set(fields)) != len(fields):
        raise ValueError(f'Duplicate column in {name}')
    writer.writerow(fields)

    def append(row):
        if len(row) != len(fields):
            raise ValueError(f'{name} has {len(row)} cells, expected {len(fields)}')
        writer.writerow(row)
    return append


def read_table(name):
    with (TABLES / name).open(newline='') as f:
        return list(csv.DictReader(f))


def stamp(hour):
    return datetime.fromtimestamp(start_s + 3600 * int(hour), timezone.utc).strftime('%Y-%m-%dT%H:00Z')


def check(ok, run, field, actual, expected, t=''):
    if not ok:
        issues.append({'run': run, 'hour': int(t) if t != '' else None, 'field': field,
                       'actual': str(actual), 'expected': str(expected)})


def exact(run, label, reference, observed, offset=0):
    """Compare raw 64-bit patterns, including signed zeros."""
    a = reference.view(np.uint64)
    b = observed.view(np.uint64)
    if a.shape != b.shape:
        check(False, run, label + '.shape', b.shape, a.shape)
        return False
    if np.array_equal(a, b):
        return True
    at = np.unravel_index(np.argmax(a != b), a.shape)
    check(False, run, f'{label}[{at[-1]}]', hex(int(b[at])), hex(int(a[at])),
          offset + at[0] if a.ndim == 2 else '')
    return False


def digest(*arrays):
    h = hashlib.sha256()
    for a in arrays:
        h.update(memoryview(np.ascontiguousarray(a)).cast('B'))
    return h.hexdigest()


def pair(name, panel, se, sb, ref, initial=None, verify_light=False):
    """Record an untouched full reference vs the observed core.
    Compare the non-recording V1 bootstrap path as well when requested.
    """
    beg, end = ref.t_start, ref.t_end
    sl = slice(beg, end)
    if initial is None:
        sf, si = RUN.fresh_state(ref.nav0)
    else:
        sf, si = (a.copy() for a in initial)
    pre = float(sf[C.S_NAV] + sf[C.S_NAVC])
    outsf, outsi, st = (np.zeros_like(x) for x in (ref.state_f, ref.state_i, ref.streams))
    tr = np.zeros((end - beg, len(F)))
    status = observe(panel, ref.ovl, se, sb, ref.params, sf, si, beg, end, int(initial is None),
                     st, outsf, outsi, 1, tr)
    check(ref.status == status == 0, name, 'engine_status', (ref.status, status), (0, 0))
    done = int(np.sum(tr[:, F['completed']]))
    check(done == end - beg, name, 'completed', done, end - beg)
    arrays = [('float_state', ref.state_f[sl], outsf[sl]),
              ('integer_state', ref.state_i[sl], outsi[sl]), ('streams', ref.streams[sl], st[sl]),
              ('final_float', ref.final_f, sf), ('final_integer', ref.final_i, si)]
    result = [exact(name, label, a, b, beg) for label, a, b in arrays]
    common = digest(*(a for _, a, _ in arrays))
    traced = digest(*(b for _, _, b in arrays))
    light_ok = ''
    if verify_light:
        light = RUN.run(panel, se, sb, ref.params, record=0)
        check(light.status == ref.status, name, 'record=0 status', light.status, ref.status)
        light_ok = int(all([light.status == ref.status,
                            exact(name, 'light_final_float', ref.final_f, light.final_f),
                            exact(name, 'light_final_integer', ref.final_i, light.final_i),
                            exact(name, 'light_streams', ref.streams, light.streams)]))
    residual, rv, lg = ACC.reconcile(panel, ref.ovl, ref.state_f, ref.streams, pre, beg, end)
    nav = ref.state_f[sl, C.S_NAV] + ref.state_f[sl, C.S_NAVC]
    nav_error = float(np.max(np.abs(nav - rv)))
    principal = abs((float(nav[-1]) - pre) - math.fsum(map(math.fsum, ref.streams[sl])))
    check(residual <= RESID, name, 'independent ledger', residual, RESID,
          beg + np.argmax(np.abs(rv - lg)))
    check(nav_error <= RESID, name, 'engine ledger', nav_error, RESID,
          beg + np.argmax(np.abs(nav - rv)))
    check(principal <= PRINCIPAL, name, 'principal', principal, PRINCIPAL)
    row_eq([name, beg, end, done, ref.status, status, *map(int, result), light_ok, common, traced,
            residual, nav_error, principal])
    return tr, (done, int(all(result)), light_ok, residual, nav_error, principal, common)


def bootstrap(panel, se, sb, rules):
    """Check all paths, including the actual V1 non-recording route.
    The second panel construction independently maps every source field.
    """
    T = len(panel)
    n, block, seed = rules['bootstrap']['paths'], rules['bootstrap']['block_hours'], rules['seed']
    if (n, block, seed) != (1000, 168, 20230623):
        raise ValueError('Unexpected bootstrap rules')
    paths = read_table('bootstrap_paths.csv')
    if len(paths) != n:
        raise ValueError('Expected exactly 1000 V1 paths')
    write = table('f7_paths.csv', 'path status hours draws_equal joint_panel_equal '
                  'record_one_equal record_zero_equal index_sha256 trajectory_sha256 '
                  'ledger_residual_usd engine_residual_usd principal_error_usd '
                  'final_nav strategy_apy floor_apy paired_difference liquidations halts trims '
                  'pending_usdc max_fresh_lb_excess_usd max_stale_lb_excess_usd')
    draws = table('f7_block_starts.csv', 'path ' + ' '.join(
        f'block_{i}' for i in range(math.ceil(T / block))))
    child = np.random.SeedSequence(seed).spawn(n)
    nav0 = rules['operating_point_usd']
    p = RL.params_vector(rules, nav0)
    strategy, floors, errors, counts = [], [], [], []
    gross, premium = {}, {}
    for spot, perp in ((C.P_SPOT_E, C.P_PERP_E), (C.P_SPOT_B, C.P_PERP_B)):
        gross[spot] = np.r_[1., panel[1:, spot] / panel[:-1, spot]]
        premium[perp] = 1.0 + (panel[:, perp] / panel[:, spot] - 1.0)
    for i, raw in enumerate(paths):
        name = f'F7_{i:04d}'
        idx = BS.block_indices(T, block, np.random.Generator(np.random.PCG64(child[i])))
        pp = BS.resample_panel(panel, idx)
        generator = np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed, spawn_key=(i,))))
        starts = generator.integers(T, size=math.ceil(T / block))
        draws([i, *starts])
        manual = ((starts[:, None] + np.arange(block)) % T).ravel()[:T]
        draws_ok = exact(name, 'circular_indices', manual, idx)
        expected = np.empty_like(panel)
        for col in (C.P_OI_E, C.P_OI_B, C.P_OI_STALE):
            expected[:, col] = panel[:, col]
        for col in (C.P_FUND_E, C.P_FUND_B, C.P_STETH_G, C.P_AAVE_G, C.P_DEPTH_DAY, C.P_STALE):
            expected[:, col] = panel[manual, col]
        for spot, perp in ((C.P_SPOT_E, C.P_PERP_E), (C.P_SPOT_B, C.P_PERP_B)):
            moves = gross[spot][manual]
            moves[0] = 1.
            expected[:, spot] = panel[0, spot] * np.multiply.accumulate(moves)
            expected[:, perp] = expected[:, spot] * premium[perp][manual]
        panel_ok = exact(name, 'joint_panel', expected, pp)
        ref = RUN.run(pp, se, sb, p, record=1)
        _, (hours, full, light, resid, engine, principal, sha) = pair(
            name, pp, se, sb, ref, verify_light=True)
        nav = ref.final_nav()
        apy = (nav / nav0) ** (8760.0 / T) - 1.0
        floor = float(np.expm1(float(np.sum(np.log1p(panel[manual, C.P_AAVE_G]))) * 8760.0 / T))
        liq, halt = int(ref.final_i[C.SI_LIQ]), int(ref.final_i[C.SI_HALTS])
        for col, value in {'path': str(i), 'apy': '%.10g' % apy, 'floor_apy': '%.10g' % floor,
                           'liquidations': str(liq), 'halts': str(halt), 'status': str(ref.status)}.items():
            check(raw[col] == value, name, 'V1 table ' + col, value, raw[col])
        f = ref.state_f
        s_e, s_b = f[:, C.S_SHORT_E] * pp[:, C.P_PERP_E], f[:, C.S_SHORT_B] * pp[:, C.P_PERP_B]
        mismatch = (np.abs(f[:, C.S_ETH_UNITS] * pp[:, C.P_SPOT_E] - s_e)
                    + np.abs(f[:, C.S_BTC_UNITS] * pp[:, C.P_SPOT_B] - s_b))
        excess = (f[:, C.S_VENUE_EQ] + mismatch + 0.5 * (s_e + s_b)
                  - p[C.PR_LB_CAP] * (f[:, C.S_NAV] + f[:, C.S_NAVC]))
        stale = pp[:, C.P_STALE] > 0
        fresh_max = float(np.max(excess[~stale]))
        stale_max = float(np.max(excess[stale])) if np.any(stale) else ''
        check(fresh_max <= 0.01, name, 'fresh loss bound', fresh_max, 0.01)
        write([i, ref.status, hours, int(draws_ok), int(panel_ok), full, light, digest(idx), sha,
               resid, engine, principal, nav, apy, floor, apy - floor, liq, halt, ref.final_i[C.SI_TRIM],
               math.fsum(ref.final_f[C.S_PEND0:C.S_PEND3 + 1]), fresh_max, stale_max])
        strategy.append(apy)
        floors.append(floor)
        errors.append((resid, engine, principal))
        counts.append((ref.status, liq, halt, draws_ok and panel_ok, full, light, hours))
        if (i + 1) % 200 == 0:
            print(f'Checked {i + 1}/{n} F7 paths', flush=True)
    strategy, floors, counts = np.asarray(strategy), np.asarray(floors), np.asarray(counts)
    q = lambda a, quant: float(np.quantile(a, quant, method='linear'))
    stats = {'paths': n, 'block_hours': block, 'seed': seed, 'apy_mean': float(np.mean(strategy)),
             'paths_failed_status': int(np.count_nonzero(counts[:, 0])),
             'paths_with_liquidation': int(np.count_nonzero(counts[:, 1])),
             'paths_with_halt': int(np.count_nonzero(counts[:, 2])),
             'beats_floor_share': float(np.mean(strategy > floors)),
             'excess_p5': q(strategy - floors, .05)}
    for k in (50, 5, 1):
        stats[f'apy_p{k}'] = q(strategy, k / 100)
        stats[f'floor_apy_p{k}'] = q(floors, k / 100)
    official = json.loads((TABLES / 'bootstrap_2m.json').read_text())
    for col, val in stats.items():
        check(val == official[col], 'F7', col, val, official[col])
    return {**stats, 'marginal_p5_strictly_beats_floor': stats['apy_p5'] > stats['floor_apy_p5'],
            'total_hours': int(counts[:, 6].sum()), 'verified_draws_and_panels': int(counts[:, 3].sum()),
            'record_one_matches': int(counts[:, 4].sum()), 'record_zero_matches': int(counts[:, 5].sum()),
            'max_ledger_error_usd': max(r[0] for r in errors),
            'max_engine_error_usd': max(r[1] for r in errors),
            'max_principal_error_usd': max(r[2] for r in errors)}


def capacity(panel, ref, tr, archived):
    """Count strict reductions at the ordered stages of the actual decision.
    Measured simultaneous reductions are not an attribution of P&L.
    """
    nav0 = int(ref.nav0)
    key = f'base_{nav0}'
    nav = ref.state_f[:, C.S_NAV] + ref.state_f[:, C.S_NAVC]
    held = (ref.state_f[:, [C.S_SHORT_E, C.S_SHORT_B]]
            * panel[:, [C.P_PERP_E, C.P_PERP_B]])
    total = held.sum(axis=1)
    target = .45 * nav
    below = total < .98 * target
    legacy = below & (.01 * np.minimum(panel[:, C.P_OI_E], panel[:, C.P_OI_B]) < .5 * target)
    for k, v in [('oi_bound_hours', legacy.sum()), ('below_target_hours', below.sum())]:
        check(int(archived[k]) == v, key, k, v, archived[k])
    check('%.10g' % nav[-1] == archived['final_nav'], key, 'V1 final_nav', nav[-1], archived['final_nav'])
    if nav0 == 2000000:
        exact(key, 'V1 nav', np.load(TABLES / 'nav_series_2m.npy'), nav)
    col = lambda name: tr[:, F[name]]
    clip = ref.params[C.PR_CLIP_USD]
    plan = col('planned') > 0
    reductions = col('shortfall_red') > 0
    lb = (col('lb_paired_passes') + col('lb_spot_passes')) > 0
    planned_by_asset = []
    for a, asset in enumerate(('ETH', 'BTC')):
        x = lambda name: col(name + str(a))
        y = lambda name: x('asset_' + name)
        wish, limit, want, before = x('raw'), x('limit'), x('want'), x('held')
        step = y('delta')
        up = y('up_delta')
        room, has_room = y('room'), y('room_checked') > 0
        has_cash = y('cash_checked') > 0
        # A downward change can be clipped before the upward pass is checked.
        # Neither the post-OI wish nor the originally planned clip guarantees a fill.
        oi = plan & (wish > limit)
        clipped = plan & ((step < -clip) | (up > clip))
        funding = has_room & (room < y('up'))
        cash = y('cash_limit') > 0
        tie_oi = plan & (wish == limit)
        tie_clip = plan & ((step == -clip) | (up == clip))
        tie_funding = has_room & (room == y('up'))
        tie_cash = has_cash & (y('pay') == y('cash'))
        tight = oi.astype(int) + clipped + funding + cash
        tie = tie_oi | tie_clip | tie_funding | tie_cash
        # Identify all active stages and the last strict restriction in event order.
        final = np.select((cash, funding, clipped, oi), ('cash', 'funding', 'clip', 'oi'), 'none')
        flags = {'oi': oi, 'plan_clip': plan & (np.abs(want - before) > clip),
                 'execution_clip': clipped, 'funding': funding, 'cash': cash,
                 'multiple': tight > 1, 'oi_tie': tie_oi, 'clip_tie': tie_clip,
                 'funding_tie': tie_funding, 'cash_tie': tie_cash, 'any_tie': tie,
                 'last_oi': final == 'oi', 'last_clip': final == 'clip',
                 'last_funding': final == 'funding', 'last_cash': final == 'cash',
                 'ordinary_fill': (y('buy') + y('sell')) > 0}
        planned_by_asset.append(flags)
        # Numeric controls on active branches. Keep V1 floating-point noise visible.
        expected = np.minimum(wish, limit)
        exact(key, asset + '_oi', expected[plan], want[plan])
        correct_plan = before + np.clip(want - before, -clip, clip)
        exact(key, asset + '_plan', correct_plan[plan], x('plan')[plan])
        exact(key, asset + '_room', np.minimum(room, y('up'))[has_room], y('after_room')[has_room])
        for check_name, actual, bound in [
            ('buy', y('buy'), np.where(has_cash, np.where(cash, y('affordable'), y('after_room')), 0.)),
            ('sell', y('sell'), y('down'))]:
            bound = np.where(bound >= 1., bound, 0.)
            err = np.abs(actual - bound)
            check(err.max() <= RESID, key, asset + '_fill_' + check_name, err.max(), RESID, err.argmax())
        # Row fields shared by both assets describe the whole book and must not be summed.
        cols = [nav, target, total, below.astype(int), legacy.astype(int), panel[:, C.P_OI_STALE].astype(int),
                col('stale').astype(int), col('deadman').astype(int), ref.state_i[:, C.SI_HALTED],
                plan.astype(int), col('decision_nav'), before, wish, limit, want, x('plan'),
                step, up, y('down'), y('up'), has_room.astype(int), room, y('cap_saturated').astype(int),
                y('after_room'), has_cash.astype(int), y('cash'), y('pay'), y('affordable'), y('dust'),
                y('buy'), y('sell'), y('spot_buy'), y('spot_sell'), y('buy_slip') + y('sell_slip'),
                held[:, a], col('margin_raw'), col('margin_req'), col('margin_target'), col('margin_cap'),
                col('equity'), col('inflight_net'), col('shortfall_red'), col('lb_paired'), col('lb_spot'),
                col('lb_paired_passes').astype(int), col('lb_spot_passes').astype(int),
                *(v.astype(int) for v in flags.values()), final]
        for t, vals in enumerate(zip(*cols)):
            row_hour([nav0, asset, t, stamps[t], *vals])
    for asset, flags in zip(['ETH', 'BTC', 'either'], [*planned_by_asset, {
            k: planned_by_asset[0][k] | planned_by_asset[1][k] for k in planned_by_asset[0]}]):
        chosen = total if asset == 'either' else held[:, int(asset == 'BTC')]
        row_cap([nav0, asset, len(nav), np.mean(chosen / nav), np.mean(chosen / target),
                 int(plan.sum()), int(col('stale').sum()), int(below.sum()), int(legacy.sum()),
                 *(int(mask.sum()) for mask in flags.values()), int((flags['oi'] & legacy).sum()),
                 int((flags['oi'] & ~legacy).sum()), int((legacy & ~flags['oi']).sum()),
                 int(reductions.sum()), int(lb.sum()), int((col('margin_raw') > col('margin_cap')).sum()),
                 int((col('margin_req') > 0).sum()), -math.fsum(ref.streams[:, C.ST_SLIP])])
    return {'size_usd': nav0, 'mean_short_nav': float(np.mean(total / nav)),
            'legacy_oi_hours': int(legacy.sum()), 'below_target_hours': int(below.sum()),
            'actual_hours_either_asset': {k: int(mask.sum()) for k, mask in flags.items()},
            'shortfall_trim_hours': int(reductions.sum()), 'loss_bound_trim_hours': int(lb.sum()),
            'slippage_usd': -math.fsum(ref.streams[:, C.ST_SLIP])}


FLAG_NAMES = ('oi plan_clip execution_clip funding cash multiple oi_tie clip_tie funding_tie '
              'cash_tie any_tie last_oi last_clip last_funding last_cash ordinary_fill')
CAP_HOURLY = ('nav0 asset t label_utc nav target total_short below_target legacy_oi v1_daily_stale '
              'stale deadman halted planned decision_nav held_pre_plan wish_before_oi oi_limit '
              'wish_after_oi plan_after_clip raw_change_at_decrease raw_change_at_increase '
              'clipped_decrease clipped_increase room_checked room margin_saturated after_room '
              'cash_checked cash_available spot_outlay cash_limited_perp dust bought_perp sold_perp bought_spot '
              'sold_spot routine_slippage_usd short_end raw_margin_requirement margin_requirement '
              'margin_target posted_cap venue_before_request netted_pending shortfall_reduction '
              'lb_paired_reduction lb_spot_reduction lb_paired_passes lb_spot_passes '
              + FLAG_NAMES + ' final_strict_limit')
CAP_SUMMARY = ('nav0 asset hours mean_short_to_nav mean_short_to_total_target planned_hours stale_hours '
               'below_target_hours legacy_oi_hours ' + ' '.join(k + '_hours' for k in FLAG_NAMES.split()) +
               ' oi_and_legacy_hours oi_only_hours legacy_only_hours shortfall_trim_hours lb_trim_hours '
               'margin_cap_reduced_requirement_hours margin_requirement_hours book_slippage_usd')


TRANSFER_HEADER = ('run scenario anchor_index delay_h hours status requested_failures actual_failures '
                   'remaining_budget requests immediate_credits queued_requests attempted_landings '
                   'successful_landings credited_landings capped_landings overflows withdrawals '
                   'retries_same_hour_as_failure max_pending_slots opening_pending_usdc requested_usdc '
                   'credited_usdc failed_refunds_usdc excess_refunds_usdc overflow_refunds_usdc '
                   'closing_pending_usdc withdrawal_usdc same_hour_retry_usdc refund_reuse_lower_usdc '
                   'refund_reuse_upper_usdc route_gas_usdc max_abs_hourly_gas_error_usd '
                   'max_abs_movement_error_usdc request_balance_error_usdc min_actual_delay_h '
                   'max_actual_delay_h failure_hours')
EVENT_HEADER = ('run t label_utc event request_hour due_hour slot delay_h amount_usdc credit_usdc '
                'failed_refund_usdc excess_refund_usdc overflow_refund_usdc gas_usdc '
                'landing_cap_usdc venue_before_credit_usdc reserve_before_landings_usdc '
                'reserve_after_landings_usdc reserve_before_request_usdc reserve_after_request_usdc '
                'same_hour_failed_refunds_usdc reuse_lower_usdc reuse_upper_usdc')


def transfers(name, scenario, ref, tr, initial, failures=0, fixture=False):
    """Match by queue slot until it is released. Gas and refunds are distinct flows.
    A refunded dollar is fungible. Show feasible reuse bounds instead of tagging it.
    """
    sf, si = initial
    p = ref.params
    lat = int(p[C.PR_LATENCY])
    beg, end = ref.t_start, ref.t_end
    delay, failed_hours = [], []
    queue = {j: (None, int(si[C.SI_PENDH0 + j]), sf[C.S_PEND0 + j])
             for j in range(4) if si[C.SI_PENDH0 + j] >= 0}
    opening = math.fsum(x[2] for x in queue.values())
    slots = len(queue)
    n_request = n_queued = n_immed = n_attempts = n_credit = n_cap = 0
    n_overflow = n_withdraw = n_retry = 0
    error = gas_error = 0.
    flow = {k: [] for k in ('requested', 'credited', 'failed', 'excess', 'overflow',
                            'withdrawn', 'retry', 'low', 'high', 'gas')}

    def err(field, value):
        nonlocal error
        error = max(error, abs(value))
        check(abs(value) <= RESID, name, field, value, RESID, t)

    for t in range(beg, end):
        r = tr[t - beg]
        val = lambda k: r[F[k]]
        pending = math.fsum(x[2] for x in queue.values())
        fail = excess = credit = 0.
        spent = 0.
        fee = p[C.PR_GAS_LEG] * p[C.PR_ROUTE_LEGS] * ref.ovl[t, C.O_COST_MULT]

        def event(kind, origin, due, j, amount, credited=0., failed=0., returned=0.,
                  overflow=0., gas=0., cap='', venue='', low=0., high=0.):
            if fixture:
                return
            row_event([name, t, stamps[t], kind, origin, due, j,
                       t - origin if origin is not None and kind in ('credit', 'failure', 'immediate') else '',
                       amount, credited, failed, returned, overflow, gas, cap, venue,
                       val('reserve_before_land'), val('reserve_after_land'),
                       val('reserve_before_request'), val('reserve_after_request'),
                       fail if kind in ('enqueue', 'immediate', 'overflow') else '', low, high])
        for j in range(4):
            slot = lambda k: val('slot_' + k + str(j))
            amount = slot('amt')
            is_due = (j in queue and queue[j][1] <= t and ref.state_i[t, C.SI_DEAD] == 0)
            check(bool(amount) == is_due, name, f'slot {j} due', amount, is_due, t)
            if not amount:
                continue
            origin, due, expected = queue.pop(j, (None, -1, 0.))
            err('attempted amount', expected - amount)
            check(due == slot('due') and t >= due, name, 'attempt due', (slot('due'), t), due, t)
            if origin is not None:
                delay.append(t - origin)
                check(t - origin == lat, name, 'actual landing delay', t - origin, lat, t)
            n_attempts += 1
            failed, credited, returned = slot('failed'), slot('credit'), slot('excess')
            err('landing conservation', amount - failed - credited - returned)
            should_fail = n_attempts <= failures
            check(should_fail == bool(failed), name, 'failure order', bool(failed), should_fail, t)
            if failed:
                failed_hours.append(t)
                event('failure', origin, due, j, amount, failed=failed)
            else:
                cap, venue = slot('cap'), slot('equity')
                err('capped credit', credited - min(amount, max(0., cap - venue)))
                n_credit += int(credited > 0)
                n_cap += int(returned > 0)
                event('credit', origin, due, j, amount, credited, returned=returned, cap=cap, venue=venue)
            fail += failed
            excess += returned
            credit += credited
        err('landing refunds', val('reserve_after_land') - val('reserve_before_land') - fail - excess)
        err('landing credits', val('venue_after_land') - val('venue_before_land') - credit)
        request, immediate, queued, overflow = map(val, ('request', 'immediate', 'queued', 'overflow'))
        if val('margin_req') > 0:
            err('pending netting', val('inflight_net') - math.fsum(x[2] for x in queue.values()))
            trigger = val('equity') + val('inflight_net') < val('margin_req')
            check(trigger == bool(val('triggered')), name, 'trigger', bool(val('triggered')), trigger, t)
            if trigger:
                need = val('margin_target') - val('equity') - val('inflight_net')
                err('request net of transit', request - max(0., min(need, val('available'))))
        err('request split', request - immediate - queued - overflow)
        low = high = 0.
        if request:
            n_request += 1
            err('gas rate', val('gas') - fee)
            err('request cash', val('reserve_before_request') - val('reserve_after_request')
                - request + overflow - fee)
            spent += fee
            if fail:
                n_retry += 1
                # Bound principal reuse after reserving gas from available cash.
                low = max(0., request - max(0., val('reserve_before_request') - fee - fail))
                high = min(request, fail)
            if queued:
                j, due = int(val('assigned_slot')), int(val('due'))
                check(j == next((i for i in range(4) if i not in queue), -1), name,
                      'first available slot', j, sorted(queue), t)
                check(due == t + lat, name, 'queue due', due, t + lat, t)
                queue[j] = (t, due, queued)
                n_queued += 1
                event('enqueue', t, due, j, queued, gas=fee, low=low, high=high)
            elif overflow:
                n_overflow += 1
                check(len(queue) == 4, name, 'full queue', len(queue), 4, t)
                event('overflow', t, '', '', request, overflow=overflow, gas=fee, low=low, high=high)
            elif immediate:
                n_immed += 1
                delay.append(0)
                check(lat == 0, name, 'instant credit', lat, 0, t)
                event('immediate', t, t, '', request, immediate, gas=fee, low=low, high=high)
        withdrawal = val('withdrawal') + val('halt_withdrawal')
        if withdrawal:
            n_withdraw += 1
            spent += fee
            event('halt_withdrawal' if val('halt_withdrawal') else 'withdrawal', None, '', '',
                  withdrawal, gas=fee)
        for k, amount in zip(flow, (request, credit + immediate, fail, excess, overflow, withdrawal,
                                    request if fail else 0., low, high, spent)):
            if amount:
                flow[k].append(amount)
        slots = max(slots, len(queue))
        for j in range(4):
            _, due, amount = queue.get(j, (None, -1, 0.))
            err(f'pending slot {j}', amount - ref.state_f[t, C.S_PEND0 + j])
            check(due == ref.state_i[t, C.SI_PENDH0 + j], name, f'slot {j} scheduled hour',
                  ref.state_i[t, C.SI_PENDH0 + j], due, t)
        err('pending movement', math.fsum(z[2] for z in queue.values()) - pending - queued
            + credit + fail + excess)
        diff = abs(spent * ref.ovl[t, C.O_USDC_PX] + ref.streams[t, C.ST_GAS])
        gas_error = max(gas_error, diff)
        check(diff <= RESID, name, 'gas', diff, RESID, t)
        check(ref.state_i[t, C.SI_TOPUP] - si[C.SI_TOPUP] == n_request,
              name, 'request count', ref.state_i[t, C.SI_TOPUP] - si[C.SI_TOPUP], n_request, t)
        check(ref.state_i[t, C.SI_FAILS] - si[C.SI_FAILS] == len(failed_hours),
              name, 'failed landing count', ref.state_i[t, C.SI_FAILS] - si[C.SI_FAILS], len(failed_hours), t)
    check(len(failed_hours) == failures, name, 'failures', len(failed_hours), failures)
    budget = int(ref.final_i[C.SI_FAIL_BUDGET])
    check(budget == 0, name, 'unspent budget', budget, 0)
    closing = math.fsum(x[2] for x in queue.values())
    totals = {k: math.fsum(v) for k, v in flow.items()}
    difference = abs(math.fsum([opening, totals['requested'], -totals['credited'], -totals['failed'],
                                -totals['excess'], -totals['overflow'], -closing]))
    check(difference <= PRINCIPAL, name, 'transfer conservation', difference, PRINCIPAL)
    row = [name, scenario, beg - 1 if beg else '', lat, end - beg, ref.status, failures,
           len(failed_hours), budget, n_request, n_immed, n_queued, n_attempts, n_attempts - len(failed_hours),
           n_credit, n_cap, n_overflow, n_withdraw, n_retry, slots, opening, totals['requested'],
           totals['credited'], totals['failed'], totals['excess'], totals['overflow'], closing,
           totals['withdrawn'], totals['retry'], totals['low'], totals['high'], totals['gas'],
           gas_error, error, difference, min(delay, default=''), max(delay, default=''),
           '|'.join(map(str, failed_hours))]
    if not fixture:
        row_transfer(row)
    return dict(zip(TRANSFER_HEADER.split(), row, strict=True))


def stress(base, panel, se, sb, index, rules):
    """Reuse the actual V1 catalog and selected event file in the run tree."""
    cat, extrema = SC.build_catalog(base, panel, len(panel))
    anchors = SC.pick_anchors(base, panel, extrema)
    from run_all import census_specs
    events, census = census_specs(panel, len(panel), index)
    expected_events = 32 if len(panel) == 30504 else 6
    check(len(events) == expected_events, 'F8', 'eligible event overlays', len(events), expected_events)
    official = read_table('stress_battery.csv')
    records = {(r['scenario'], int(r['anchor_requested']), r['route_path']): r for r in official}
    if len(records) != len(official):
        raise ValueError('Duplicate scenario keys in reference')
    info, seen = [], set()

    def one(spec, h, lat):
        path = 'stressed' if lat else 'normal'
        key = (spec['name'], h, path)
        name = f'{spec["name"]}@{h}_d{lat}'
        ref, ovl, end, meta = SC.run_scenario(base, panel, se, sb, spec, h, lat, rules)
        used = meta['h0_used']
        initial = RUN.clone_state(base, used)
        tr, stat = pair(name, panel, se, sb, ref, initial)
        required = spec['horizon'] if spec['horizon'] is not None else len(panel) - used - 1
        check(stat[0] == required, name, 'required hours', stat[0], required)
        check(key in records and key not in seen, name, 'unique V1 scenario', key, True)
        seen.add(key)
        if key in records:
            original = records[key]
            pre = initial[0][C.S_NAV] + initial[0][C.S_NAVC]
            after = ref.state_f[ref.t_start:end, C.S_NAV] + ref.state_f[ref.t_start:end, C.S_NAVC]
            values = {'anchor_used': used, 'status': ref.status, 'hours_simulated': stat[0],
                      'coverage_complete': int(stat[0] == required),
                      'loss_end_frac': '%.10g' % ((after[-1] - pre) / pre),
                      'loss_trough_frac': '%.10g' % ((after.min() - pre) / pre),
                      'conservation_gap_usd': '%.10g' % stat[5],
                      'reconciliation_resid': '%.10g' % stat[3]}
            for field, column in [('liquidations', C.SI_LIQ), ('trims', C.SI_TRIM),
                                  ('halts', C.SI_HALTS), ('topups', C.SI_TOPUP),
                                  ('topup_failures_actual', C.SI_FAILS)]:
                values[field] = ref.final_i[column] - initial[1][column]
            for field, val in values.items():
                check(str(val) == original[field], name, field, val, original[field])
        if spec['family'] == 'F8' or (spec['name'] == 'F1_gap_market_+15' and lat == 2):
            info.append(transfers(name, spec['name'], ref, tr, initial, spec.get('failures_requested', 0)))

    for spec in cat:
        for h in anchors:
            for lat in ([spec['latency']] if 'latency' in spec else [0, 2]):
                one(spec, h, lat)
    for spec in events:
        one(spec, spec['fixed_anchor'], spec['latency'])
    check(seen == set(records), 'stress', 'unmatched V1 rows', sorted(set(records) - seen), [])
    return {'scenarios': len(seen), 'anchors': len(anchors), 'eligible_event_overlays': len(events),
            'transfer_runs_including_f1_reference': len(info),
            'f1_reference_runs': sum(r['scenario'].startswith('F1_') for r in info),
            'transfer_totals_by_delay': {str(lat): {
                k: math.fsum(r[k] for r in info if r['delay_h'] == lat)
                for k in ('requests', 'queued_requests', 'attempted_landings', 'actual_failures',
                          'requested_failures', 'retries_same_hour_as_failure', 'overflows',
                          'requested_usdc', 'credited_usdc', 'failed_refunds_usdc', 'excess_refunds_usdc',
                          'overflow_refunds_usdc', 'closing_pending_usdc', 'route_gas_usdc')}
                for lat in (2, 4, 8)}}


def sensitivities(panel, se, sb, rules):
    """The base is already checked. F6 appears once among the four changes."""
    rows = {r['variant']: r for r in read_table('sensitivities.csv')}
    for variant in ('n_stepdown_30', 'n_stepdown_40', 'reserve_zero_yield', 'cost_doubling'):
        p = RL.params_vector(rules, 2e6)
        pp, overlay = panel, None
        if variant.startswith('n_stepdown_'):
            p[C.PR_N_TARGET] = int(variant.rsplit('_', 1)[1]) / 100
        elif variant == 'reserve_zero_yield':
            pp = panel.copy()
            pp[:, C.P_AAVE_G] = 0.
        else:
            overlay = SC.ovl_cost_mult(len(pp), 2.)
        ref = RUN.run(pp, se, sb, p, ovl=overlay)
        pair(variant, pp, se, sb, ref)
        check('%.10g' % ref.final_nav() == rows[variant]['final_nav'], variant, 'V1 final_nav',
              ref.final_nav(), rows[variant]['final_nav'])


def test_overflow(rules):
    """Prespecified queue mechanics fixture. No market history or estimated performance."""
    pp = np.zeros((1, C.NPANEL))
    pp[:, [C.P_SPOT_E, C.P_PERP_E]] = 2000.
    pp[:, [C.P_SPOT_B, C.P_PERP_B]] = 40000.
    pp[:, [C.P_OI_E, C.P_OI_B]] = 5e9
    zero = np.zeros((1, C.NNODES))
    sf, si = RUN.fresh_state(2e6)
    for j in range(4):
        sf[C.S_PEND0 + j] = 1.
        sf[C.S_RESERVE] -= 1.
        si[C.SI_PENDH0 + j] = 8 + j
    p = RL.params_vector(rules, 2e6, 8)
    ref = RUN.run(pp, zero, zero, p, state_f=sf.copy(), state_i=si.copy(), fresh_init=0)
    name = 'synthetic_full_queue'
    tr, stat = pair(name, pp, zero, zero, ref, (sf, si))
    rec = transfers(name, 'fixture', ref, tr, (sf, si), fixture=True)
    check(rec['overflows'] == 1 and rec['actual_failures'] == 0 and rec['route_gas_usdc'] == 1.5
          and rec['requested_usdc'] == rec['overflow_refunds_usdc']
          and rec['closing_pending_usdc'] == rec['opening_pending_usdc'] == 4.,
          name, 'overflow refund and gas', rec, 'full refund, four slots unchanged, one gas charge')
    return rec


def execute():
    global observe, F, start_s, stamps, row_eq, row_hour, row_cap, row_transfer, row_event
    global C, RUN, RL, SC, BS, ACC, core, njit
    source = (ROOT / 'study/engine/core.py').read_bytes()
    if hashlib.sha256(source).hexdigest() != CORE_SHA:
        raise ValueError('Unexpected V1 core hash')
    sys.path.insert(0, str(ROOT / 'study'))
    sys.path.insert(0, str(ROOT / 'study/scripts'))
    from numba import njit
    from engine import constants as C, runner as RUN, rules as RL, scenarios as SC
    from engine import bootstrap as BS, accounting as ACC, core
    from engine.numba_shim import NUMBA_ACTIVE
    if not NUMBA_ACTIVE or Path(core.__file__).resolve() != ROOT / 'study/engine/core.py':
        raise ValueError('V1 core path or Numba configuration mismatch')
    observe, F, observed_source = observer(source)
    json_out('observation_map.json', {'core_sha256': CORE_SHA, 'fields': F,
             'observed_source_sha256': hashlib.sha256(observed_source.encode()).hexdigest()})
    panel, se, sb, index = RUN.load_processed()
    if len(panel) != index['T_hours'] or len(panel) not in (28383, 30504):
        raise ValueError('Expected the complete original or refreshed period')
    start_s = index['window_start_s']
    stamps = [stamp(i) for i in range(len(panel))]
    rules = RL.load_rules()
    row_eq = table('equality.csv', 'run t_start t_end_exclusive completed_hours original_status '
                   'observed_status float_states_equal integer_states_equal streams_equal final_float_equal '
                   'final_integer_equal record_zero_equal original_sha256 observed_sha256 '
                   'ledger_residual_usd engine_residual_usd principal_error_usd')
    row_hour = table('capacity_hourly.csv.gz', CAP_HOURLY)
    row_cap = table('capacity_summary.csv', CAP_SUMMARY)
    row_transfer = table('transfer_runs.csv', TRANSFER_HEADER)
    row_event = table('transfer_events.csv.gz', EVENT_HEADER)
    caps = []
    normal = []
    archived = {int(r['nav0']): r for r in read_table('capacity_base_runs.csv')}
    for size in rules['sizes_usd']:
        key = f'base_{int(size)}'
        ref = RUN.run_base(size, panel=panel, slip_e=se, slip_b=sb, rules=rules)
        tr, _ = pair(key, panel, se, sb, ref)
        caps.append(capacity(panel, ref, tr, archived[int(size)]))
        normal.append(transfers(key, 'base', ref, tr, RUN.fresh_state(size)))
        if size == 2e6:
            base = ref
    print('Checked three base trajectories and capacity decisions', flush=True)
    delayed = RUN.run_base(2e6, latency_hours=2, panel=panel, slip_e=se, slip_b=sb, rules=rules)
    tr, _ = pair('base_2000000_d2', panel, se, sb, delayed)
    two_hour = transfers('base_2000000_d2', 'base_delayed', delayed, tr, RUN.fresh_state(2e6))
    summary = {'hours': len(panel), 'first_utc': stamps[0], 'last_utc': stamps[-1],
               'capacity': caps, 'normal_transfer_runs': normal, 'two_hour_base': two_hour,
               'synthetic_overflow': test_overflow(rules)}
    sensitivities(panel, se, sb, rules)
    summary['stress'] = stress(base, panel, se, sb, index, rules)
    print('Checked stress, F8 queues and sensitivities', flush=True)
    summary['f7'] = bootstrap(panel, se, sb, rules)
    return summary


def main():
    global ROOT, TABLES, OUT, stack, issues
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    ROOT, OUT = (Path(s).resolve() for s in sys.argv[1:])
    TABLES = ROOT / 'reports/tables'
    if not all((ROOT / k).is_dir() for k in ('study', 'data', 'frozen_rules', 'reports/tables')):
        raise SystemExit('Missing run directory')
    OUT.mkdir(parents=True, exist_ok=True)
    if any(OUT.iterdir()):
        raise SystemExit('Output directory must be empty')
    issues = []
    try:
        with ExitStack() as stack:
            os.environ['NUMBA_CACHE_DIR'] = stack.enter_context(tempfile.TemporaryDirectory(dir=OUT))
            summary = execute()
        with (OUT / 'equality.csv').open() as f:
            paired = list(csv.DictReader(f))
        summary['equality'] = {
            'runs_including_fixture': len(paired),
            'differing_hashes': sum(r['original_sha256'] != r['observed_sha256'] for r in paired),
            'max_ledger_error_usd': max(float(r['ledger_residual_usd']) for r in paired),
            'max_engine_error_usd': max(float(r['engine_residual_usd']) for r in paired),
            'max_principal_error_usd': max(float(r['principal_error_usd']) for r in paired)}
        summary['technical_issues'] = len(issues)
        json_out('summary.json', summary)
    except Exception as exc:
        issues.append({'run': 'execution', 'field': type(exc).__name__,
                       'actual': str(exc).replace(str(ROOT), 'RUN_ROOT').replace(str(OUT), 'OUTPUT')})
        raise
    finally:
        json_out('issues.json', issues)
    print(f'Checked {len(paired)} paired runs. {len(issues)} technical discrepancies.')
    if issues:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
