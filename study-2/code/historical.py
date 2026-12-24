"""Historical reports for the four $2m books. Reads only the isolated reference and caller's arrays."""
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
import math

import numpy as np


N, CAPITAL, EXT, START = 30504, 2_000_000., 28383, 1687478400
HOURS = START + 3600 * np.arange(N, dtype=np.int64)
STREAMS = ('funding price_spot price_perp steth_floor aave_reserve perp_fees '
           'spot_fees slippage gas venue_event depeg').split()
REGIMES = ('crash', 'rally', 'chop_pos_funding', 'chop_neg_funding')


def check(test, name):
    if not test:
        raise ValueError('Historical evidence mismatch in ' + name)


def utc(s):
    return datetime.fromtimestamp(int(s), timezone.utc).isoformat().replace('+00:00', 'Z')


def stamp(s):
    d = datetime.fromisoformat(s.replace('Z', '+00:00'))
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def route(raw, validation):
    samples = read(raw/'bridge/deposit_credit_lineage_v2.json')['samples']
    wins = read(raw/'bridge/block_gap_samples.json')['windows']
    check(len(samples) == 182 and len(wins) == 15 and
          sum(s['window'] == '2026-10-15' for s in samples) == 6 and
          all(len(w['consecutive_gaps_s']) == 60 for w in wins), 'route coverage')
    credit = np.array([s['credit_latency_s'] for s in samples], dtype=float)
    gaps = [v for w in wins for v in w['consecutive_gaps_s']]
    counts = Counter(gaps)
    pmf = Counter()
    for a, na in sorted(counts.items()):
        for b, nb in sorted(counts.items()):
            for c in credit:
                pmf[10 + a + b + float(c)] += na * nb
    support = sorted(pmf)
    cum = np.cumsum([pmf[v] for v in support])
    timing = read(validation/'timing_seconds.json')
    for percentile in (50, 95, 99):
        p = percentile/100
        u = 1 - (1-p)/3
        quant = lambda values: float(np.quantile(values, u, method='inverted_cdf'))
        bound = 10 + 2*quant(gaps) + quant(credit)
        conv = support[np.searchsorted(cum, p*cum[-1])]
        r = timing[str(percentile)]
        check(conv == r['independent_composition'] and bound == r['discrete_dependence_bound'],
              'route quantiles')
    registered = read(raw/'census/census.json')['events']
    selection = rows(validation/'event_selection.csv')
    events = {e['id']: e for e in registered}
    check(len(events) == len(selection) == 17 and sum(int(r['cases']) for r in selection) == 32,
          'route selections')
    for r in selection:
        e = events[r['candidate']]
        h = int((e['start_epoch_s'] - START)//3600)
        eligible = e['route_relevant'] and 25 <= h <= N-200
        check(h == e['index'] and r['end_of_anchor'] == utc(HOURS[h]) and
              r['first_simulated_hour'] == utc(HOURS[h+1]) and
              int(r['cases']) == 2*eligible, r['candidate'])
    return dict(inherited_credits=176, october_credits=6, windows=[w['window'] for w in wins],
                individual_block_gaps=len(gaps), p_seconds=timing, registered_events=selection,
                limits=['Each modeled redemption and transfer adds a five-second submission assumption to a block-gap proxy.',
                        'Composition assumes independent empirical legs. The discrete bound uses inverse empirical CDFs with a third of the tail budget per leg.',
                        'Matched bridge records can miss slow deposits, unsuccessful attempts and withdrawal delays. Same-hour credit remains an assumption.',
                        'The inherited 30 July 2025 noon anchor is 22 hours after the official floored start. Scheduled notices do not establish a disruption.'])


def provenance(raw, proc, results, panel):
    v = results/'validation'
    index, clock = read(v/'panel.json'), read(v/'source_clock.json')
    check(index == read(proc/'index.json') and index['T_hours'] == N and
          index['window_start_s'] == START and index['window_end_s'] == HOURS[-1],
          'hour grid')
    raw_hashes = read(v/'derived.json')
    for name, expected in raw_hashes.items():
        check(digest(raw/name) == expected, name)
    prefixes = read(v/'prefix_tests.json')
    check([p['hours'] for p in prefixes if p['passed']] == [4000, 12000, 20000, EXT],
          'inherited physical truncations')
    stale = [utc(t) for t in HOURS[panel[:, 10] != 0]]
    check(len(stale) == 3 and all(s['missing_utc'] == stale for s in clock['funding'].values()),
          'funding gaps')
    check(np.count_nonzero(panel[:, 12]) == 6095, 'legacy daily flag')
    daily = {}
    for coin in ('ETH', 'BTC'):
        mid = rows(v/f'daily_mid_{coin}.csv')
        err = np.array([float(r['difference_bp']) for r in mid])
        stats = clock['daily'][coin+'_mid']
        check(index['perp_reconstruction_validation'][coin]['n_overlap'] == 4987 and
              len(mid) == stats['n'] == 996 and np.max(np.abs(err)) == stats['max_abs_bp'],
              coin+' mark validation')
        daily[coin] = dict(**stats, mean_signed_bp=float(np.mean(err)),
                           worst_signed_bp=float(err[np.argmax(abs(err))]))
        for key, count in (('depth', 6504), ('open_interest', 6096)):
            s = clock['daily'][coin+'_'+key]
            check(s['last_raw'] == '2026-04-03T00:00:00Z' and s['prior_date_missing'] == count
                  and s['extension_carry'] == N-EXT and s['legacy_flag'] == 6095, coin+' '+key)
    eth = next(r for r in read(raw/'hyperliquid/meta.json')['universe'] if r['name'] == 'ETH')
    check(eth['szDecimals'] == 4, 'ETH precision')
    references = ['validation/'+f for f in ('panel.json', 'source_clock.json', 'prefix_tests.json',
                  'derived.json', 'daily_mid_ETH.csv', 'daily_mid_BTC.csv', 'notice_reconciliation.csv',
                  'event_selection.csv', 'timing_seconds.json', 'vintage_fields.json', 'vintage_hourly.csv.gz')]
    references.extend(['method/rules.json', 'method/registry.yaml', 'DATA_APPENDIX.md'])
    return dict(reference='Study 1 private a0f6cee498d64e20919299548440cd5959dad4b1',
                provenance='Retain inputs/inputs.json, inputs/registry/sources.json, capture records and byte inventories in the pinned private archive.',
                replay_sha256={name: digest(results/name) for name in references},
                normalized_sha256=raw_hashes, inherited_truncations=prefixes,
                D1_D2=dict(funding=clock['funding'], gaps=index['gap_census'],
                           clock='Floor settlements to hours. Use the preceding Coinbase candle close. Missing funding is zero and the premium carries. Subhour availability is uncertain.'),
                D3=index['perp_reconstruction_validation'], D4_mid=daily,
                D4_D5=dict(records=clock['daily'],
                           limits='Dated depth and USD open interest enter the next UTC day. Every extension hour carries 3 April 2026. The legacy flag only counts hours more than 48 hours past the last timestamp.'),
                D6_D7_D9=clock['yields'], D8='DTB3 discount rate with a one-day lag, skipping missing observations. Hold 91 days and convert the return to hourly growth.',
                D10=route(raw, v), notice_coverage=clock['notice_coverage'], exclusions=index['registry']['exclusions'],
                D11=dict(eth_size_decimals=eth['szDecimals'], assumptions=read(results/'method/rules.json')['costs'],
                         limits='The modeled 2% maintenance rate, fees, historical execution and $10 incremental hedge minimum cannot be inferred from a single venue snapshot.'))


def growth_sources(out, arm, raw, proc, panel):
    """Check the five strictly prior APY series and Treasury clock. Preserve all applied rate observations."""
    bench = {k: np.load(proc/f'bench_{k}_g.npy') for k in ('steth', 'aave', 'tbill', 'susde', 'sdai')}
    sources = {'native': 'aave_v3_arbitrum_usdc_native', 'bridged': 'aave_v3_arbitrum_usdce',
               'steth': 'lido_steth', 'susde': 'ethena_susde', 'sdai': 'sky_sdai'}
    reserve = [None]*N
    with (out/f'rates_{arm}.csv').open('x', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['series', 'snapshot_utc', 'first_label_utc', 'last_label_utc', 'labels',
                    'first_age_h', 'last_age_h', 'apy_pct', 'base_pct', 'reward_pct', 'tvl_usd'])
        for key, source in sources.items():
            data = [d for d in read(raw/'defillama'/(source+'.json'))['data'] if d.get('apy') is not None]
            timestamps = np.array([stamp(d['timestamp']) for d in data])
            check(np.all(np.diff(timestamps) >= 0), source+' ordering')
            # As in the engine, retain the first observation at each whole second.
            _, keep = np.unique(timestamps.astype(np.int64), return_index=True)
            timestamps = timestamps[keep]
            data = [data[j] for j in keep]
            pos = np.searchsorted(timestamps, HOURS, side='left')-1
            use = pos >= 0
            if key == 'bridged':
                use &= HOURS < stamp('2023-06-29T00:00:00Z')
            rates = np.array([d['apy'] for d in data], dtype=float)/100.
            lookup = (np.power(1.+rates, 1/8760.)-1.)[pos[use]]
            series = bench['aave' if key in ('native', 'bridged') else key]
            check(np.array_equal(lookup, series[use]), source+' aligned growth')
            indices = np.flatnonzero(use)
            unique, first, count = np.unique(pos[use], return_index=True, return_counts=True)
            for j, start, n in zip(unique, first, count):
                z = data[j]
                a, b = HOURS[indices[start]], HOURS[indices[start+n-1]]
                w.writerow([source, z['timestamp'], utc(a), utc(b), n, (a-timestamps[j])/3600,
                            (b-timestamps[j])/3600, z['apy'], z.get('apyBase'), z.get('apyReward'), z.get('tvlUsd')])
            if key in ('native', 'bridged'):
                for t in indices:
                    check(reserve[t] is None, 'overlapping reserve pools')
                    reserve[t] = (key, data[pos[t]], (HOURS[t]-timestamps[pos[t]])/3600.)
    check(all(reserve) and reserve[144][0] == 'native' and reserve[143][0] == 'bridged', 'pool cutover')
    check(np.array_equal(bench['steth'], panel[:, 6]) and np.array_equal(bench['aave'], panel[:, 7]),
          'panel rates')
    dated = [(stamp(d), float(v)/100) for d,v in list(csv.reader((raw/'fred/DTB3.csv').read_text().splitlines()))[1:]
             if v.strip() not in ('', '.')]
    day, discount = np.asarray(dated).T
    pos = np.searchsorted(day, HOURS-86400, side='right')-1
    check(pos.min() >= 0, 'Treasury coverage')
    bill = (np.power(1. + 91*discount/(360.-91*discount), 1./2184)-1.)[pos]
    check(np.array_equal(bill, bench['tbill']), 'Treasury series')
    bench['composite_50steth_50zero'] = 0.5*bench['steth']
    return bench, reserve


def reserve_comparison(out, arm, reserve, requests, transfers):
    tvl = np.array([float(s['tvlUsd']) for _, s, _ in reserve])
    check(np.isfinite(tvl).all() and tvl.min() >= 0, 'prior pool values')
    with (out/f'reserve_{arm}.csv').open('x', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['t', 'label_utc', 'pool', 'prior_snapshot', 'age_h', 'tvl_usd',
                    'requested_usdc', 'above_snapshot', 'withdrawn_from_venue_usdc'])
        for t in np.flatnonzero((requests > 0) | (transfers > 0)):
            pool, s, age = reserve[t]
            w.writerow([t, utc(HOURS[t]), pool, s['timestamp'], age, tvl[t],
                        requests[t], int(requests[t] > tvl[t]), transfers[t]])
    return dict(comparison='One outgoing margin request at a time, at modeled parity. A prior pool value cannot establish realizable yield, available cash, withdrawal capacity or settlement.',
                full_and_subsets={name: dict(labels=len(tvl[sl]), minimum_snapshot_usd=float(tvl[sl].min()),
                    hours_below_2m=int(np.sum(tvl[sl] < CAPITAL)),
                    requests=int(np.sum(requests[sl] > 0)), requested_usdc=math.fsum(requests[sl]),
                    above_snapshot=int(np.sum(requests[sl] > tvl[sl])),
                    venue_withdrawals=int(np.sum(transfers[sl] > 0)), withdrawn_usdc=math.fsum(transfers[sl]))
                    for name, sl in [('full', slice(None)), ('bridged', slice(144)),
                                     ('native', slice(144, None)), ('extension', slice(EXT, None))]})


def historical(out, updated, results, arm, nav, requests, transfers, x, streams):
    """All arrays use zero-based close labels on the normal route. Transfer quantities are face units."""
    nav, requests, transfers, x, streams = [np.asarray(a, dtype=float) for a in (nav, requests, transfers, x, streams)]
    check(all(a.shape == (N,) for a in (nav, requests, transfers, x)) and streams.shape == (N, 11),
          'array layout')
    check(all(np.isfinite(a).all() for a in (nav, requests, transfers, x, streams)), 'nonfinite inputs')
    check(requests.min() >= 0 and transfers.min() >= 0, 'transfer signs')
    raw, proc = updated/'data/raw', updated/'data/processed'
    panel = np.load(proc/'panel.npy')
    regimes = np.load(proc/'regimes.npy')
    check(panel.shape == (N, 13) and regimes.shape == (N,), 'refreshed panel')
    evidence = provenance(raw, proc, results, panel)
    bench, reserve = growth_sources(out, arm, raw, proc, panel)
    flows = reserve_comparison(out, arm, reserve, requests, transfers)
    floor = CAPITAL*np.cumprod(1.+bench['aave'])
    check(np.array_equal(floor, np.load(results/'tables/floor_nav_series_2m.npy')), 'reserve trajectory')
    if arm == 'A':
        check(np.array_equal(nav, np.load(results/'tables/nav_series_2m.npy')), 'refreshed A trajectory')
        check(flows['full_and_subsets']['extension']['requests'] == 222 and
              flows['full_and_subsets']['extension']['above_snapshot'] == 2, 'A extension requests')
    comparators = {}
    for name, g in bench.items():
        i = 5736 if name == 'susde' else 0
        check(g.shape == (N,) and np.isnan(g[:i]).all() and np.isfinite(g[i:]).all(), name+' overlap')
        rate = float(np.expm1(np.sum(np.log1p(g[i:]))*8760./(N-i)))
        opening = float(nav[i-1]) if i else CAPITAL
        own = (float(nav[-1])/opening)**(8760./(N-i))-1 if opening > 0 and nav[i:].min() > 0 else None
        comparators[name] = dict(first_index=i, start=utc(HOURS[i]), last=utc(HOURS[-1]), labels=N-i,
                                 strategy_opening_usd=opening, strategy_growth=own, benchmark_growth=rate,
                                 strategy_edge_bp=(own-rate)*1e4 if own is not None else None)
    prior = np.r_[CAPITAL, nav[:-1]]
    period = np.arange(N)
    years = HOURS.astype('datetime64[s]').astype('datetime64[Y]').astype(int)+1970
    groups = {}
    masks = [('full', period >= 0), ('overlap', period < EXT), ('extension', period >= EXT)]
    masks.extend((str(y), years == y) for y in sorted(set(years)))
    masks.extend((name, regimes == i) for i, name in enumerate(REGIMES))
    check(np.array_equal(np.bincount(regimes), [3751, 5496, 20037, 1220]), 'regime counts')
    for name, mask in masks:
        labels = np.flatnonzero(mask)
        i, j, n = labels[0], labels[-1], len(labels)
        disjoint = name in REGIMES
        opening = float(prior[i])
        start_floor = float(floor[i-1]) if i else CAPITAL
        valid = (nav[mask] > 0).all() and (prior[mask] > 0).all()
        if disjoint:
            logs = np.sum(np.log1p(nav[mask]/prior[mask]-1.)) if valid else None
            gain = float(np.expm1(logs)) if valid else None
            annual = float(np.expm1(logs*8760/n)) if valid else None
            floor_log = np.sum(np.log1p(bench['aave'][mask]))
            passive, ann_passive = float(np.expm1(floor_log)), float(np.expm1(floor_log*8760/n))
        else:
            gain = float(nav[j])/opening-1 if valid else None
            annual = (float(nav[j])/opening)**(8760/n)-1 if valid else None
            passive = float(floor[j])/start_floor-1
            ann_passive = (float(floor[j])/start_floor)**(8760/n)-1
        means = float(np.mean(nav[mask]))
        components = {}
        for k, stream in enumerate(STREAMS):
            total = math.fsum(streams[mask, k])
            components[stream] = dict(usd=total, per_initial_dollar=total/CAPITAL,
                                      annual_on_mean_nav=total/means*(8760/n) if valid else None)
        groups[name] = dict(labels=n, disjoint=disjoint, first=utc(HOURS[i]), last=utc(HOURS[j]),
                            opening_usd=None if disjoint else opening, ending_usd=None if disjoint else float(nav[j]),
                            reserve_opening_usd=None if disjoint else start_floor,
                            reserve_ending_usd=None if disjoint else float(floor[j]),
                            strategy_cumulative=gain, strategy_annualized=annual,
                            reserve_cumulative=passive, reserve_annualized=ann_passive,
                            short_to_nav_mean=float(np.mean(x[mask]/nav[mask])) if valid else None,
                            active_hours=int(np.sum(x[mask] > 0)), stream_contributions=components)
    payload = dict(arm=arm, capital_usd=CAPITAL, historical_insolvency=bool((nav <= 0).any()),
                   comparators=comparators, periods=groups, reserve_requests=flows, sources=evidence,
                   conventions=['Growth and contributions are fractions except where labeled. Calendar years 2023 and 2026 are partial.',
                                'Regimes compound disjoint hourly growth including entry costs. The trailing 720-hour normalized basket is classified at strict ±15%, then by the sign of up to 168 trailing hourly funding observations.',
                                'The all-reserve trajectory compounds 30,504 credits, including entry. The strategy has 30,503 accrual intervals. Comparators use log compounding over their matched labels and exclude token price moves.',
                                'Both forms of USDC switch at par on 29 June 2023 UTC. Staking is modeled unit growth at par. Actual yield, liquidity and trading access remain uncertain.'])
    with (out/f'history_{arm}.json').open('x') as f:
        json.dump(payload, f, sort_keys=True, indent=2, allow_nan=False)
        f.write('\n')
