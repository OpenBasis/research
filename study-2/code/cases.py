"""Study 2 case inputs, following Study 1's refreshed supplementary.py.

Use only after checking the isolated Study 1 export, panel and results.
These functions prepare inputs without invoking a portfolio engine.
"""
import csv
import hashlib
from types import SimpleNamespace

import numpy as np

from engine import bootstrap as BS, constants as C, rules as RL
from engine import runner as RUN, scenarios as SC
from scripts.run_all import census_specs


T = 30504
A_ANCHORS = (6311, 6643, 9310, 9804, 9813, 14184, 14845, 15760, 19424, 27682)


def _digest(a):
    return hashlib.sha256(memoryview(np.ascontiguousarray(a)).cast('B')).hexdigest()


def _check(ok, where):
    if not ok:
        raise ValueError(f'Case input discrepancy at {where}')


def cases(panel, se, sb, index):
    """The 9 prefix rows of equality.csv. Only the fixture takes zero slippage.

    Pass fresh_init=int(init_f is None). When meta['zero_slip'] is true,
    replace BOTH curves with np.zeros((1, C.NNODES)) for that one run.
    """
    rules = RL.load_rules()
    _check(len(panel) == index['T_hours'] == T, 'history length')
    _check(se.shape == sb.shape == (index['depth_days'], C.NNODES), 'depth shape')
    _check(rules['sizes_usd'] == [5e5, 2e6, 5e6], 'capacity sizes')

    def item(name, family, money=2e6, delay=0, data=panel, ovl=None, target=None, init=(None, None)):
        p = RL.params_vector(rules, money, delay)
        if target is not None:
            p[C.PR_N_TARGET] = target
        if ovl is None:
            ovl = RUN.identity_overlay(len(data))
        meta = dict(family=family, scenario=name, nav0=money, latency=delay,
                    target=float(p[C.PR_N_TARGET]), zero_slip=family == 'fixture')
        return name, data, ovl, p, 0, len(data), *init, meta

    for money in rules['sizes_usd']:
        yield item(f'base_{int(money)}', 'base', money)
    yield item('base_2000000_d2', 'delay', delay=2)

    one = np.zeros((1, C.NPANEL))
    one[:, [C.P_SPOT_E, C.P_PERP_E]] = 2000.
    one[:, [C.P_SPOT_B, C.P_PERP_B]] = 40000.
    one[:, [C.P_OI_E, C.P_OI_B]] = 5e9
    sf, si = RUN.fresh_state(2e6)
    for j in range(4):
        sf[C.S_PEND0 + j] = 1.
        sf[C.S_RESERVE] -= 1.
        si[C.SI_PENDH0 + j] = 8 + j
    yield item('synthetic_full_queue', 'fixture', delay=8, data=one, init=(sf, si))

    for n in (30, 40):
        yield item(f'n_stepdown_{n}', 'target', target=n / 100)
    pp = panel.copy()
    pp[:, C.P_AAVE_G] = 0.
    yield item('reserve_zero_yield', 'reserve', data=pp)
    yield item('cost_doubling', 'F6', ovl=SC.ovl_cost_mult(T, 2.))


def _anchors(base, panel, extrema):
    """Retain duplicate or unavailable pre-dedup selections in metadata."""
    selected = SC.pick_anchors(base, panel, extrema)
    head = SC.margin_headroom(base, panel)
    valid = np.flatnonzero(~np.isnan(head))
    valid = valid[(valid > 24) & (valid < T - 194)]
    order = valid[np.argsort(head[valid])]
    choices = {'median_headroom': int(order[len(order) // 2]) if len(order) else None}
    lows = []
    for h in order:
        if all(abs(int(h) - j) > 168 for j in lows):
            lows.append(int(h))
        if len(lows) == 3:
            break
    for i in range(3):
        choices[f'min_headroom_{i+1}'] = lows[i] if i < len(lows) else None
    for hz, ext in extrema.items():
        for d in ('down', 'up'):
            h = max(1, int(ext[d][0]) - 1)
            choices[f'pre_extreme_{hz}h_{d}'] = h if h < T - 194 else None
    _check(set(selected) == set(choices.values()) - {None}, 'own anchor selection')
    return selected, choices


def scenarios(panel, index, hist_f, hist_i):
    """Pass A's arrays to define paired overlays, own arrays for own stresses.

    Always clone the receiving arm's complete state at beg - 1. 'inactive'
    refers to the book selecting the overlay. Check the receiving arm too.
    The returned arrays retain global t, so no adjustment to midnight is needed.
    """
    _check(len(panel) == index['T_hours'] == len(hist_f) == len(hist_i) == T, 'stress length')
    rules = RL.load_rules()
    base = SimpleNamespace(state_f=hist_f, state_i=hist_i, params=RL.params_vector(rules, 2e6))
    catalog, extrema = SC.build_catalog(base, panel, T)
    anchors, choices = _anchors(base, panel, extrema)
    events, census = census_specs(panel, T, index)
    _check(len(events) == 32 and len(census['events']) == 17, 'event census')
    selected = [(s, h, label, d) for s in catalog for h, label in anchors.items()
                for d in ([s['latency']] if 'latency' in s else [0, 2])]
    selected.extend((s, s['fixed_anchor'], 'census_event', s['latency']) for s in events)
    _check(len(selected) == 64 * len(anchors) + 32, 'stress count')
    seen = set()
    for spec, h, label, delay in selected:
        horizon = spec['horizon']
        used = h if horizon is None else min(h, T - horizon - 1)
        beg = used + 1
        end = T if horizon is None else beg + horizon
        _check(1 <= used < beg < end <= T, spec['name'])
        xe = hist_f[used, C.S_SHORT_E] * panel[used, C.P_PERP_E]
        xb = hist_f[used, C.S_SHORT_B] * panel[used, C.P_PERP_B]
        if spec.get('largest'):
            asset = 'ETH' if xe >= xb else 'BTC'
            ovl = spec['ovl_largest'](used, bool(xe >= xb))
        else:
            ovl = spec['ovl'](used)
            asset = {'F4': 'venue', 'F5': 'USDC' if 'depeg' in spec else 'both yields'}.get(
                spec['family'], 'ETH+BTC')
        key = (spec['name'], used, delay)
        labels = [k for k, j in choices.items() if j == h] if 'fixed_anchor' not in spec else [label]
        meta = dict(scenario=spec['name'], family=spec['family'], anchor_requested=h,
                    anchor_used=used, anchor_label=label, shifted=h != used, duplicate=key in seen,
                    selection_labels=labels, duplicate_selection=len(labels) > 1,
                    unavailable=[k for k, j in choices.items() if j is None],
                    inactive=bool(xe + xb <= 0), asset=asset, latency=delay,
                    route_path='stressed' if delay else 'normal', hours_required=end - beg,
                    event_hours=spec['event_hours'], failures_requested=spec.get('failures_requested', 0),
                    depeg=spec.get('depeg', 0.), overlay_sha256=_digest(ovl),
                    spec={k: v for k, v in spec.items() if not callable(v)})
        seen.add(key)
        name = f"{spec['name']}@{h}_d{delay}"
        yield name, ovl, RL.params_vector(rules, 2e6, delay), beg, end, meta


def paths(panel, results):
    """F7 on the pinned starts, checked against independent PCG64 draws."""
    rules = RL.load_rules()
    _check((len(panel), rules['seed'], rules['bootstrap']['paths'],
            rules['bootstrap']['block_hours']) == (T, 20230623, 1000, 168), 'bootstrap rules')
    directory = results / 'checks' / 'updated'
    with (directory / 'f7_paths.csv').open(newline='') as f:
        expected = list(csv.DictReader(f))
    with (directory / 'f7_block_starts.csv').open(newline='') as f:
        reader = csv.reader(f)
        _check(next(reader) == ['path'] + [f'block_{i}' for i in range(182)], 'block keys')
        starts = np.asarray(list(reader), dtype=np.int64)
    _check(starts.shape == (1000, 183) and len(expected) == 1000, 'bootstrap rows')
    children = np.random.SeedSequence(20230623).spawn(1000)
    for i, child in enumerate(children):
        name = f'F7_{i:04d}'
        row = expected[i]
        _check(int(row['path']) == starts[i, 0] == i, name + ' id')
        idx = BS.block_indices(T, 168, np.random.Generator(np.random.PCG64(child)))
        manual = ((starts[i, 1:, None] + np.arange(168)) % T).ravel()[:T]
        _check(np.array_equal(idx[::168], starts[i, 1:]) and np.array_equal(idx, manual)
               and _digest(idx) == row['index_sha256'], name + ' index')
        pp = BS.resample_panel(panel, idx)
        # OI and the daily flag stay chronological. Only spot returns are
        # fixed at the first synthetic hour. The premium there is sampled.
        for col in (C.P_OI_E, C.P_OI_B, C.P_OI_STALE):
            _check(np.array_equal(pp[:, col], panel[:, col]), name + ' chronological')
        for col in (C.P_FUND_E, C.P_FUND_B, C.P_STETH_G, C.P_AAVE_G, C.P_DEPTH_DAY, C.P_STALE):
            _check(np.array_equal(pp[:, col], panel[manual, col]), name + ' sampled')
        for spot, perp in ((C.P_SPOT_E, C.P_PERP_E), (C.P_SPOT_B, C.P_PERP_B)):
            gross = np.r_[1., panel[1:, spot] / panel[:-1, spot]][manual]
            gross[0] = 1.
            price = panel[0, spot] * np.multiply.accumulate(gross)
            premium = 1. + (panel[manual, perp] / panel[manual, spot] - 1.)
            _check(np.array_equal(pp[:, spot], price) and np.array_equal(pp[:, perp], price * premium),
                   name + ' marks')
        annual = float(np.expm1(float(np.sum(np.log1p(panel[manual, C.P_AAVE_G]))) * 8760. / T))
        _check(annual == float(row['floor_apy']), name + ' reserve')
        yield name, pp, idx, annual
