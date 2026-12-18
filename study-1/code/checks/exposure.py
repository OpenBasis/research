"""R1-M01. Attribute recorded prices and inspect fills on the existing paths.

Run after supplementary.py for both vintages. All trajectory comparisons use
the untouched engine's hashes from this build. Path indices start at zero. Event and trough hours count from the anchor.
"""
import csv
import gzip
import io
import json
import math
import sys
from pathlib import Path

import supplementary as obs
import numpy as np
from numba import njit


def read_rows(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def write_rows(path, rows):
    with path.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def span(rows, key):
    values = [r[key] for r in rows if r[key] is not None]
    return [min(values), max(values)] if values else [None, None]


def nav(f):
    return f[:, C.S_NAV] + f[:, C.S_NAVC]


def excess_units(f):
    return f[:, C.S_ETH_UNITS] - f[:, C.S_SHORT_E]


def prices(p, f, streams):
    """State and marks include the anchor, postings start one hour later.
    Only applies at parity with no venue loss and unmodified staking rates.
    """
    assert len(p) == len(f) == len(streams) + 1
    assert np.array_equal(f[:, C.S_BTC_UNITS], f[:, C.S_SHORT_B])
    eth = p[:, C.P_SPOT_E]
    prior_units = f[:-1, C.S_ETH_UNITS]
    accrued = prior_units * (1 + p[1:, C.P_STETH_G])
    extra = accrued - f[:-1, C.S_SHORT_E]
    # The base and down scenarios have no liquidation, halt or spot-only sale.
    unit_error = np.abs(extra - excess_units(f)[1:])
    assert unit_error.max() < 1e-10
    assert np.max(np.abs((accrued - prior_units) * eth[:-1] - streams[:, C.ST_STETH])) <= obs.RESID
    unhedged = extra * np.diff(eth)
    matched_e = f[:-1, C.S_SHORT_E] * -np.diff(p[:, C.P_PERP_E] - eth)
    matched_b = f[:-1, C.S_SHORT_B] * -np.diff(p[:, C.P_PERP_B] - p[:, C.P_SPOT_B])
    recorded = streams[:, C.ST_PRICE_SPOT] + streams[:, C.ST_PRICE_PERP]
    error = np.abs(unhedged + (matched_e + matched_b) - recorded)
    assert error.max() <= obs.RESID
    return unhedged, matched_e, matched_b, recorded, error, unit_error


def replay(name, p, params, overlay, start=0, end=None, initial=None):
    """Check all recorded states, streams and final buffers against the two
    digests from the original vs observer comparison, including for F7.
    """
    if end is None:
        end = len(p)
    sf, si = RUN.fresh_state(size) if initial is None else initial
    f = np.zeros((len(p), C.NSF))
    i = np.zeros((len(p), C.NSI), dtype=np.int64)
    s = np.zeros((len(p), C.NSTREAM))
    tr = np.zeros((end - start, len(F)))
    rc = observe(p, overlay, se, sb, params, sf, si, start, end, int(initial is None), s, f, i, 1, tr)
    assert rc == 0 and np.all(tr[:, F['completed']] == 1), name
    sl = slice(start, end)
    sha = obs.digest(f[sl], i[sl], s[sl], sf, si)
    ref = equality[name]
    assert sha == ref['original_sha256'] == ref['observed_sha256'], name
    return f[sl], i[sl], s[sl], tr, sha


def buys(tr):
    return tr[:, F['asset_buy0']] + tr[:, F['asset_buy1']]


def check_trims(tr, counters, opening=0):
    # A C4 reduction increments the same counter separately. Repeated C5
    # passes within one hour contribute just one increment.
    c4 = tr[:, F['shortfall_red']] > 0
    c5 = (tr[:, F['lb_paired']] > 0) | (tr[:, F['lb_spot']] > 0)
    assert np.array_equal(np.diff(counters[:, C.SI_TRIM], prepend=opening), c4.astype(int) + c5)
    return c5


def historical(base):
    windows = json.loads((out / 'windows.json').read_bytes())
    split = windows['refreshed_overlap']['hours']
    assert (split, T) == (28383, 30504)
    f, i, s, tr, sha = replay(f'base_{size}', panel, base.params, base.ovl)
    assert sha == obs.digest(base.state_f, base.state_i, base.streams, base.final_f, base.final_i)
    assert not np.any(i[:, [C.SI_LIQ, C.SI_HALTS]]) and not np.any(s[0, list(C.BASIS_COMPONENTS)])
    u, e, b, recorded, err, unit_err = prices(panel, f, s[1:])
    result = {}
    for period, window, sub in [('full', 'full', slice(None)),
                                ('overlap', 'refreshed_overlap', slice(0, split - 1)),
                                ('extension', 'extension', slice(split - 1, None))]:
        direct, matched, total = map(math.fsum, (u[sub], (e + b)[sub], recorded[sub]))
        flows = windows[window]['streams_usd']
        assert abs(total - (flows['price_spot'] + flows['price_perp'])) <= obs.RESID
        result[period] = dict(transitions=len(u[sub]), unhedged_usd=direct, matched_usd=matched,
                              matched_eth_usd=math.fsum(e[sub]), matched_btc_usd=math.fsum(b[sub]),
                              recorded_usd=total, unhedged_pct=100 * direct / total,
                              max_error_usd=max(err[sub]), max_unit_error_eth=max(unit_err[sub]))
    for key in ('unhedged_usd', 'matched_usd', 'recorded_usd'):
        assert abs(result['full'][key] - result['overlap'][key] - result['extension'][key]) <= obs.RESID

    units = excess_units(f)
    spot = panel[:, C.P_SPOT_E]
    value = units * spot
    pct = 100 * value / nav(f)
    trim = check_trims(tr, i)
    assert not np.any(tr[:, [F['shortfall_red'], F['lb_spot']]])
    reduction = tr[:, F['lb_paired']]
    bought = buys(tr)
    both = trim & (bought > 0)
    assert np.array_equal(reduction > 0, trim)
    assert units[0] == 0 and np.min(np.diff(units)) >= 0

    # Reconstruct the actual first C5 test from executed ordinary flows.
    # No C4 reductions, no pending funds, no forced exit on this base path.
    col = lambda key: tr[:, F[key]]
    def pair_field(key):
        return col('asset_' + key + '0') + col('asset_' + key + '1')
    short_e, short_b = [col('held' + k) + col('asset_buy' + k) - col('asset_sell' + k)
                        for k in ('0', '1')]
    short = short_e + short_b
    slip = pair_field('buy_slip') + pair_field('sell_slip')
    costs = (bought + pair_field('sell')) * base.params[C.PR_FEE_PERP] + slip
    spot_cost = (pair_field('spot_buy') + pair_field('spot_sell')) * base.params[C.PR_FEE_SPOT]
    venue = col('venue_after_land') + col('immediate') - col('withdrawal') - costs
    equity = col('decision_nav') + s[:, C.ST_GAS] - costs - spot_cost
    mismatch = (np.abs(value + short_e * (spot / panel[:, C.P_PERP_E] - 1))
                + np.abs(short_b * (panel[:, C.P_SPOT_B] / panel[:, C.P_PERP_B] - 1)))
    excess = venue + mismatch + .5 * short - equity * base.params[C.PR_LB_CAP]
    fresh = col('stale') == 0
    assert np.array_equal((excess > .001) & fresh, trim)
    held = f[:, C.S_SHORT_E] * panel[:, C.P_PERP_E] + f[:, C.S_SHORT_B] * panel[:, C.P_PERP_B]
    assert np.max(np.abs(short[fresh] - reduction[fresh] - held[fresh])) <= obs.RESID

    # Cross-check the operating ledger inputs and both postings row by row.
    stamps = []
    with gzip.open(tables / 'operating_ledger.csv.gz', 'rt') as file:
        for t, r in enumerate(csv.DictReader(file)):
            stamps.append(r['utc'])
            assert float(r['nav']) == f[t, C.S_NAV] + f[t, C.S_NAVC]
            for key in ('P_SPOT_E', 'P_SPOT_B', 'P_PERP_E', 'P_PERP_B', 'P_STETH_G'):
                assert float(r[key]) == panel[t, getattr(C, key)]
            for key in ('S_ETH_UNITS', 'S_BTC_UNITS', 'S_SHORT_E', 'S_SHORT_B'):
                assert float(r[key]) == f[t, getattr(C, key)]
            assert float(r['price_spot']) == s[t, C.ST_PRICE_SPOT]
            assert float(r['price_perp']) == s[t, C.ST_PRICE_PERP]
    assert len(stamps) == T and stamps[split] == windows['extension']['start']
    with (out / 'exposure_hourly.csv.gz').open('wb') as file, gzip.GzipFile(
            filename='', fileobj=file, mode='wb', mtime=0, compresslevel=5) as z, io.TextIOWrapper(z) as txt:
        writer = csv.writer(txt, lineterminator='\n')
        writer.writerow('t utc unhedged_eth unhedged_value_usd unhedged_pct unhedged_usd matched_eth_usd '
                        'matched_btc_usd recorded_usd abs_error_usd ordinary_buys_usd paired_trim_usd '
                        'pre_C5_nav_usd pre_C5_venue_usd pre_C5_short_usd pre_C5_mismatch_usd '
                        'pre_C5_excess_usd'.split())
        for t in range(T):
            fields = [equity[t], venue[t], short[t], mismatch[t], excess[t]] if fresh[t] else [''] * 5
            changes = [a[t - 1] for a in (u, e, b, recorded, err)] if t else [0.] * 5
            writer.writerow([t, stamps[t], units[t], value[t], pct[t], *changes, bought[t], reduction[t], *fields])
    peak = value.argmax()
    eth_mismatch = f[:, C.S_ETH_UNITS] * spot - f[:, C.S_SHORT_E] * panel[:, C.P_PERP_E]
    info = dict(trajectory_sha256=sha, split_units=units[split - 1], end_units=units[-1],
                split_spot_usd=spot[split - 1], end_spot_usd=spot[-1],
                peak_usd=max(value), peak_utc=stamps[value.argmax()], peak_pct=max(pct),
                eth_mismatch_at_peak_usd=eth_mismatch[peak],
                trim_hours=trim.sum(), paired_trim_usd=math.fsum(reduction), buy_trim_hours=both.sum(),
                extension_trim_hours=trim[split:].sum(), trim_min_pct=min(pct[trim]), trim_max_pct=max(pct[trim]),
                trim_mismatch_usd=[min(mismatch[trim]), max(mismatch[trim])],
                pre_trim_excess_usd=[min(excess[trim]), max(excess[trim])])
    return result, info, stamps


def setup(work):
    global C, RUN, BS, SC, rules, size, T, panel, se, sb, checks, out, tables, equality, observe, F
    study = work / 'updated/study'
    sys.path.insert(0, str(study))
    from engine import constants as C, runner as RUN, rules as RL, bootstrap as BS, scenarios as SC, core
    from engine.numba_shim import NUMBA_ACTIVE
    assert NUMBA_ACTIVE and Path(core.__file__).resolve() == study / 'engine/core.py'
    checks, out, tables = [work / 'results' / name for name in ('checks/updated', 'validation', 'tables')]
    eq = read_rows(checks / 'equality.csv')
    equality = {r['run']: r for r in eq}
    assert len(equality) == len(eq)
    obs.njit, obs.C, obs.core = njit, C, core
    observe, F, _ = obs.observer((study / 'engine/core.py').read_bytes())
    panel, se, sb, meta = RUN.load_processed()
    T = len(panel)
    rules = RL.load_rules()
    size = int(rules['operating_point_usd'])
    assert size == 2_000_000 and T == meta['T_hours']
    return RUN.run_base(size, panel=panel, slip_e=se, slip_b=sb, rules=rules)


def down_shocks(base, stamps):
    """Use only the original negative F1 gaps and F3 down replays on both routes.
    The price streams include the underlying path through the event and beyond.
    """
    cat, extrema = SC.build_catalog(base, panel, T)
    anchors = SC.pick_anchors(base, panel, extrema)
    def selected(name):
        return ((name.startswith('F1_gap_') and '_-' in name)
                or (name.startswith('F3_hist_') and name.endswith('_down')))
    specs = {spec['name']: spec for spec in cat if selected(spec['name'])}
    expected = {(name, h, route) for name in specs for h in anchors for route in ('normal', 'stressed')}
    rows = []
    for r in read_rows(tables / 'stress_battery.csv'):
        name, requested, route = r['scenario'], int(r['anchor_requested']), r['route_path']
        if not selected(name):
            continue
        expected.remove((name, requested, route))
        spec = specs[name]
        delay = 0 if route == 'normal' else 2
        ref, overlay, end, meta = SC.run_scenario(base, panel, se, sb, spec, requested, delay, rules)
        h, event = meta['h0_used'], meta['event_hours']
        assert meta['coverage_complete'] and h == int(r['anchor_used']) and event == int(r['event_hours'])
        assert ref.status == int(r['status']) == 0 and end - h - 1 == int(r['hours_simulated']) == 168
        f, i, s, tr, sha = replay(f'{name}@{requested}_d{delay}', panel, ref.params, overlay,
                                  h + 1, end, RUN.clone_state(base, h))
        assert not int(r['halts']) and not int(r['liquidations'])
        c5 = check_trims(tr, i, base.state_i[h, C.SI_TRIM])
        assert i[-1, C.SI_TRIM] - base.state_i[h, C.SI_TRIM] == int(r['trims'])
        sl = slice(h, end)
        p = panel[sl].copy()
        assert np.all(overlay[sl, C.O_USDC_PX] == 1) and np.all(overlay[sl, C.O_FLOOR_MULT] == 1)
        p[:, [C.P_SPOT_E, C.P_PERP_E]] *= overlay[sl, C.O_PXMULT_E, None]
        p[:, [C.P_SPOT_B, C.P_PERP_B]] *= overlay[sl, C.O_PXMULT_B, None]
        states = np.vstack((base.state_f[h], f))
        u, e, b, recorded, err, _ = prices(p, states, s)
        balance = nav(states)
        trough = int(balance[1:].argmin()) + 1
        assert '%.10g' % ((balance[trough] - balance[0]) / balance[0]) == r['loss_trough_frac']
        row = dict(family=spec['family'], scenario=name, route_path=route, anchor_requested=requested,
                   anchor_used=h, anchor_utc=stamps[h], trajectory_sha256=sha, event_hours=event,
                   eth_overlay=int(np.any(overlay[sl, C.O_PXMULT_E] != 1)), trough_hour=trough,
                   anchor_unhedged_eth=excess_units(states)[0], max_error_usd=max(err))
        for label, stop in [('event', event), ('trough', trough), ('week', len(u))]:
            delta = balance[stop] - balance[0]
            assert abs(delta - math.fsum(map(math.fsum, s[:stop]))) <= obs.RESID
            for key, value in [('unhedged_usd', math.fsum(u[:stop])), ('matched_usd', math.fsum((e + b)[:stop])),
                               ('recorded_usd', math.fsum(recorded[:stop])), ('nav_change_usd', delta),
                               ('trim_hours', c5[:stop].sum()),
                               ('buy_trim_hours', (c5[:stop] & (buys(tr)[:stop] > 0)).sum())]:
                row[label + '_' + key] = value
        rows.append(row)
    assert not expected
    write_rows(out / 'exposure_down.csv', rows)
    stats = {}
    for family in ('F1', 'F3'):
        group = [r for r in rows if r['family'] == family]
        shocked = [r for r in group if r['eth_overlay']]
        stats[family] = dict(runs=len(group), event_negative=sum(r['event_unhedged_usd'] < 0 for r in group),
                             eth_overlay_runs=len(shocked),
                             eth_overlay_event_unhedged_usd=span(shocked, 'event_unhedged_usd'),
                             trim_runs=sum(int(r['week_trim_hours'] > 0) for r in group),
                             buy_trim_runs=sum(int(r['week_buy_trim_hours'] > 0) for r in group),
                             max_error_usd=max(r['max_error_usd'] for r in group),
                             **{k: span(group, k) for k in group[0] if k.endswith('_usd')
                                and k != 'max_error_usd'})
    return stats


def halted_paths(params):
    """Repeat the peak-to-halt calculation on every halted path. The peak is
    the highest *recorded* NAV before the halt. C6 itself uses decision NAV
    and its high-water mark, before that hour's closeout trades.
    """
    paths = read_rows(checks / 'f7_paths.csv')
    official = read_rows(tables / 'bootstrap_paths.csv')
    starts = np.loadtxt(checks / 'f7_block_starts.csv', delimiter=',', dtype=np.int64, skiprows=1)
    block = rules['bootstrap']['block_hours']
    assert len(paths) == len(official) == rules['bootstrap']['paths']
    assert starts.shape == (len(paths), 1 + math.ceil(T / block))
    rows = []
    cost_cols = [C.ST_FEE_PERP, C.ST_FEE_SPOT, C.ST_SLIP, C.ST_GAS]
    for k, (r, source) in enumerate(zip(paths, official, strict=True)):
        assert k == int(r['path']) == int(source['path']) == starts[k, 0]
        assert int(r['halts']) == int(source['halts']) in (0, 1)
        assert int(r['status']) == int(source['status']) == 0 and int(r['hours']) == T
        if not int(r['halts']):
            continue
        idx = ((starts[k, 1:, None] + np.arange(block)) % T).ravel()[:T]
        assert obs.digest(idx) == r['index_sha256']
        p = BS.resample_panel(panel, idx)
        f, i, s, tr, sha = replay(f'F7_{k:04d}', p, params, RUN.identity_overlay(T))
        assert sha == r['trajectory_sha256'] and nav(f)[-1] == float(r['final_nav'])
        assert i[-1, C.SI_HALTS] == 1 and i[-1, C.SI_LIQ] == 0
        check_trims(tr, i)
        halt = int(np.flatnonzero(i[:, C.SI_HALTED])[0])
        decision = tr[:, F['decision_nav']]
        hwm = f[:, C.S_HWM]
        triggered = ((decision <= (1 - params[C.PR_DD_HALT]) * hwm)
                     & (tr[:, F['stale']] == 0) & (tr[:, F['deadman']] == 0))
        assert np.flatnonzero(triggered)[0] == halt and i[halt, C.SI_HALTS] == 1
        assert np.all(f[halt, [C.S_ETH_UNITS, C.S_BTC_UNITS, C.S_SHORT_E, C.S_SHORT_B]] == 0)
        equity = nav(f)
        peak = int(np.argmax(equity[:halt]))
        before, through = slice(peak + 1, halt), slice(peak + 1, halt + 1)
        pct = excess_units(f) * p[:, C.P_SPOT_E] / equity
        over = np.flatnonzero(pct[:halt] > .05)
        first = int(over[0]) if len(over) else None
        paired = tr[:, F['lb_paired']]
        bought = buys(tr)
        both = (bought > 0) & (paired > 0)
        together = both[before]
        # All costs from the recorded streams, without assigning them to
        # any particular kind of order. Includes flattening on the halt row.
        costs = -np.sum(s[:, cost_cols], axis=1)
        loss = equity[peak] - equity[halt]
        total_cost = costs[through].sum()
        assert abs(loss + math.fsum(map(math.fsum, s[through]))) <= obs.RESID
        assert abs(total_cost + math.fsum(math.fsum(s[through, col]) for col in cost_cols)) <= obs.RESID
        rows.append(dict(path=k, index_sha256=r['index_sha256'], trajectory_sha256=sha,
                         peak=peak, halt=halt, peak_to_halt_hours=halt - peak,
                         first_over_five=first, crossing_to_halt_hours=halt - first if len(over) else None,
                         last_pct=100 * pct[halt - 1], max_pct=100 * pct[:halt].max(),
                         over_five_hours=(pct[before] > .05).sum(),
                         over_five_without_paired_trim_hours=((pct[before] > .05) & (paired[before] == 0)).sum(),
                         buy_hours=(bought[before] > 0).sum(), paired_trim_hours=(paired[before] > 0).sum(),
                         buy_trim_hours=together.sum(), buy_trim_below_hours=(together & (pct[before] < .05)).sum(),
                         buy_trim_cost_usd=costs[before][together].sum(), cost_usd=total_cost,
                         peak_nav_usd=equity[peak], halt_nav_usd=equity[halt], peak_to_halt_loss_usd=loss,
                         decision_nav_usd=decision[halt], hwm_usd=hwm[halt],
                         decision_drawdown_pct=100 * (1 - decision[halt] / hwm[halt]),
                         recorded_drawdown_pct=100 * loss / equity[peak]))
    assert len(rows) == json.loads((tables / 'bootstrap_2m.json').read_bytes())['paths_with_halt']
    write_rows(out / 'exposure_halts.csv', rows)
    by_apy = sorted(paths, key=lambda row: float(row['strategy_apy']))
    path_659 = next(r['cost_usd'] for r in rows if r['path'] == 659)
    return dict(paths=len(paths), halts=len(rows), hash_matches=sum(
                    r['trajectory_sha256'] == paths[r['path']]['trajectory_sha256'] for r in rows),
                crossed=sum(r['first_over_five'] is not None for r in rows),
                below_at_last=sum(int(r['last_pct'] < 5) for r in rows),
                with_buy_trim=sum(int(r['buy_trim_hours'] > 0) for r in rows),
                with_buy_trim_below=sum(int(r['buy_trim_below_hours'] > 0) for r in rows),
                over_five_without_paired_trim=sum(int(r['over_five_without_paired_trim_hours'] > 0) for r in rows),
                max_cost_path=max(rows, key=lambda r: r['cost_usd'])['path'], path_659_usd=path_659,
                above_659_rounded=sum(round(r['cost_usd']) > round(path_659) for r in rows),
                bottom_10_halts=sum(int(r['halts']) for r in by_apy[:10]),
                bottom_50_halts=sum(int(r['halts']) for r in by_apy[:50]),
                **{k: span(rows, k) for k in ('buy_trim_hours', 'cost_usd', 'buy_trim_cost_usd', 'last_pct',
                                             'max_pct', 'crossing_to_halt_hours', 'decision_drawdown_pct',
                                             'recorded_drawdown_pct', 'peak_to_halt_hours')})


def main():
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit('Use python -B code/checks/exposure.py WORK without optimization')
    base = setup(Path(sys.argv[1]).resolve())
    price, info, stamps = historical(base)
    down = down_shocks(base, stamps)
    f7 = halted_paths(base.params)
    results = dict(price=price, base=info, down=down, f7=f7)
    (out / 'exposure.json').write_text(json.dumps(results, indent=2, sort_keys=True, allow_nan=False,
                                                  default=lambda x: x.item()) + '\n')
    print(f"Checked {price['full']['transitions']} base transitions, {sum(r['runs'] for r in down.values())} "
          f"down scenarios and {f7['hash_matches']}/{f7['halts']} halted F7 paths.")


if __name__ == '__main__':
    main()
