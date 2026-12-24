"""Check the public Study 2 evidence offline. Python 3.10+ standard library."""
import csv
import gzip
import hashlib
import itertools
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEAL = 'e2c3ceedb17701c8df11c814b2a1573675660a400e29673894fc52bb43c5ad11'
INVENTORY = '2a688d5966368daed999528a206a0def811a765754751744106ee73aa4257664'
ARMS = 'ABCD'
PAIRS = {'B-A': 'BA', 'C-A': 'CA', 'D-C': 'DC', 'D-B': 'DB'}
METRICS = ('growth cumulative risk active_risk max_risk deployment matched drawdown equity_cost '
           'gross_turnover reversals overlap_eth overlap_btc cross_only time_out halts topups buys '
           'C4 C5 C5_spot fills forced_covers signed_units signed_usd mean_abs_units mean_abs_usd '
           'edge event_gain trough amplification extension').split()


def require(condition, label):
    if not condition:
        raise ValueError(label)


def close(a, b, label, abs_tol=1e-12):
    require(math.isfinite(a) and math.isfinite(b) and
            math.isclose(a, b, rel_tol=1e-12, abs_tol=abs_tol),
            f'{label}: {a!r} vs {b!r}')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def contents(name):
    path = ROOT / name
    if name.endswith('.gz'):
        with gzip.open(path, 'rb') as src:
            return src.read()
    return path.read_bytes()


def read(name):
    return json.loads(contents(name))


def items(name):
    with gzip.open(ROOT / name, 'rt', encoding='utf-8') as stream:
        for line in stream:
            yield json.loads(line)


def csv_rows(name):
    with (ROOT / name).open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def inventory():
    manifest = {}
    for line in (ROOT / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        sha, name = line.split('  ', 1)
        require(name not in manifest and re.fullmatch('[0-9a-f]{64}', sha), name)
        manifest[name] = sha
    files = set()
    for path in ROOT.rglob('*'):
        name = path.relative_to(ROOT).as_posix()
        require(not path.is_symlink(), name)
        if path.is_file() and name != 'SHA256SUMS':
            files.add(name)
    require(files == set(manifest), f'file list differs: {files ^ set(manifest)}')
    for name, sha in manifest.items():
        require(digest((ROOT / name).read_bytes()) == sha, name)
    require(manifest['DESIGN.md'] == SEAL, 'design')
    require(manifest['data/products.json'] == INVENTORY, 'reviewed inventory')
    sources = csv_rows('data/source.csv')
    require(len({r['source'] for r in sources}) == len(sources) == 32, 'source list')
    copies = [r for r in sources if r['public_file']]
    require(len(copies) == 27, 'source copies')
    for r in copies:
        name = r['public_file']
        require(manifest[name] == r['sha256'] and
                (ROOT / name).stat().st_size == int(r['bytes']), name)
    products = read('data/products.json')
    require(len(products) == 8769, 'inventory size')
    pairs = {
        'capture/A.json': 'verification/A.json',
        'capture/identity.jsonl': 'verification/identity.jsonl.gz',
        'capture/fixtures.json': 'verification/fixtures.json',
        'capture/columns.json': 'verification/columns.json',
        'capture/operated.py': 'code/generated/operated.py',
        'capture/operated.diff': 'code/generated/operated.diff',
        'check/protocol.jsonl': 'verification/protocol.jsonl.gz',
        'check/check.json': 'verification/check.json',
        'check/tickets.csv': 'verification/tickets.csv',
        'measure/measurements.jsonl': 'results/measurements.jsonl.gz',
        'summary/contrasts.jsonl': 'results/contrasts.jsonl.gz',
    }
    for arm in ARMS:
        pairs[f'capture/history_{arm}.json'] = f'results/history_{arm}.json'
    for key in ['historical', 'joint']:
        pairs[f'measure/{key}.json'] = f'results/{key}.json'
    for key in ['decision', 'stress', 'transfer_comparisons', 'paths', 'sensitivity']:
        pairs[f'summary/{key}.json'] = f'results/{key}.json'
    for key, name in pairs.items():
        require(digest(contents(name)) == products[key], key)
    print(f'File checks passed for {len(files)} listed files, the seal, {len(copies)} source copies '
          f'and {len(pairs)} archived products.')


def numbers(row):
    return {**{k: row[k] for k in METRICS if row.get(k) is not None},
            **row['streams'], **row['price_split']}


def scalar(value):
    return '' if value is None else str(value)


def load_cases():
    groups = defaultdict(dict)
    counts = Counter()
    public = csv_rows('results/cases.csv')
    check = items('verification/protocol.jsonl.gz')
    for row, projected, receipt in itertools.zip_longest(items('results/measurements.jsonl.gz'), public, check):
        require(row is not None and projected is not None and receipt is not None, 'case table length')
        kind, case, arm = row['kind'], row['case'], row['arm']
        title = f'{kind} {case} {arm}'
        counts[kind] += 1
        require(arm in ARMS and arm not in groups[kind, case], title)
        groups[kind, case][arm] = row
        require(all(scalar(row.get(k)) == v for k, v in projected.items()), title + ' CSV')
        require(all(row[k] == receipt[k] for k in ['kind', 'case', 'arm', 'fills']), title)
        require(receipt['attempts'] == row['attempted'] and
                receipt['ticket_count'] == row['signals'], title + ' tickets')
        ratio = row['end_nav'] / row['opening']
        close(ratio - 1, row['cumulative'], title)
        if kind in ('history', 'sensitivity', 'path'):
            require(row['labels'] == 30504, title)
            close(ratio ** (8760 / row['labels']) - 1, row['growth'], title)
        else:
            require(row['growth'] is None, title + ' horizon')
        streams = row['streams']
        require(len(streams) == 11, title + ' contribution count')
        close(math.fsum(streams.values()), row['end_nav'] - row['opening'], title, 1e-8)
        close(-math.fsum(streams[k] for k in ['slippage', 'gas', 'perp_fees', 'spot_fees']),
              row['equity_cost'], title + ' charges', 1e-8)
    require(counts == dict(history=4, sensitivity=28, path=4000, paired=2688, own=2016), counts)
    for (kind, case), rows in groups.items():
        if kind != 'own':
            require(set(rows) == set(ARMS), case)
    tests = list(items('verification/identity.jsonl.gz'))
    require(len(tests) == read('verification/A.json')['equal'] == 1681, 'control count')
    require(all(t['registered'] == t['sha256'] and all(t['exact']) for t in tests), 'control')
    print(f'Checked {len(public):,} case balances, costs, returns and {len(tests):,} control records.')
    return groups


def contrasts(groups):
    found = set()
    for record in items('results/contrasts.jsonl.gz'):
        key = record['kind'], record['case']
        require(key not in found, key)
        found.add(key)
        g = groups[key]
        levels = {a: numbers(g[a]) for a in ARMS}
        common = set.intersection(*(set(values) for values in levels.values()))
        diff = {k: {m: levels[x][m] - levels[y][m] for m in common}
                for k, (x, y) in PAIRS.items()}
        diff['interaction'] = {m: diff['D-C'][m] - diff['B-A'][m] for m in common}
        require(diff == record['level_differences'], key)
    require(found == {k for k in groups if k[0] != 'own'}, 'contrast coverage')
    sens = {name: {a: numbers(rows[a]) for a in ARMS}
            for (kind, name), rows in groups.items() if kind == 'sensitivity'}
    require(sens == read('results/sensitivity.json'), 'sensitivity')
    print(f'Checked {len(found):,} sets of paired differences, interactions and all seven sensitivities.')


def quantile(ordered, fraction):
    pos = (len(ordered) - 1) * fraction
    i = int(pos)
    return ordered[i] + (ordered[i + 1] - ordered[i]) * (pos - i)


def distribution(records, values, title):
    ordered = sorted(values)
    require(len(ordered) == records['n'] == 1000, title)
    for pct in (1, 5, 50, 95, 99):
        close(quantile(ordered, pct / 100), records[f'p{pct}'], title)
    for key, value in [('minimum', ordered[0]), ('maximum', ordered[-1]),
                       ('mean', math.fsum(ordered) / len(ordered))]:
        close(value, records[key], title, 1e-8)
    for key, n in [('negative', sum(x < 0 for x in values)),
                   ('zero', sum(x == 0 for x in values)),
                   ('positive', sum(x > 0 for x in values))]:
        require(n == records[key], title)
    return quantile(ordered, 0.05)


def paths(groups):
    table = read('results/paths.json')
    paired = [groups['path', f'F7_{n:04d}'] for n in range(1000)]
    sample = {a: [numbers(g[a]) for g in paired] for a in ARMS}
    reserve = [g['A']['reserve'] for g in paired]
    require(all(len({r['reserve'] for r in g.values()}) == 1 for g in paired), 'reserve pairing')
    rp5 = distribution(table['reserve'], reserve, 'reserve')
    fifth = {}
    halted = {}
    for a in ARMS:
        halted[a] = sum(bool(row['halts']) for row in sample[a])
        require(halted[a] == table['joins'][a]['halt_paths'], a)
    for metric in table['distributions']['A']:
        series = {a: [row[metric] for row in sample[a]] for a in ARMS}
        for key, (x, y) in PAIRS.items():
            series[key] = [i - j for i, j in zip(series[x], series[y])]
        series['interaction'] = [i - j for i, j in zip(series['D-C'], series['B-A'])]
        for key, values in series.items():
            p5 = distribution(table['distributions'][key][metric], values, key + ' ' + metric)
            if metric == 'growth':
                fifth[key] = p5
    tails = table['tails']['B-A']
    close(fifth['B'] - fifth['A'], tails['marginal_difference'], 'marginal fifth')
    close(fifth['B-A'], tails['paired_difference_p5'], 'paired fifth')
    lost = sum(g['B']['growth'] < g['A']['growth'] for g in paired)
    print(f"B trailed A on {lost} of 1,000 paths. Paired fifth percentile {fifth['B-A'] * 10000:+.2f} bp. "
          f"Difference of fifth percentiles {(fifth['B'] - fifth['A']) * 10000:+.2f} bp.")
    return fifth['B'], rp5, halted['A'], halted['B']


def stress(groups):
    buckets = defaultdict(list)
    for (kind, case), g in groups.items():
        if kind in ('paired', 'own'):
            for a, row in g.items():
                buckets[kind + '_' + a, row['family']].append(row)
    table = read('results/stress.json')
    require(set(buckets) == {(key, fam) for key in table for fam in table[key]}, 'stress coverage')
    for (key, family), rows in buckets.items():
        entry = table[key][family]
        worst = min(rows, key=lambda r: r['trough'])
        require(entry['n'] == len(rows) and entry['worst_case'] == worst['case'], key)
        close(entry['trough'], worst['trough'], key)
        close(entry['terminal'], min(r['cumulative'] for r in rows), key)
        for field in ['halts', 'failures', 'failures_requested']:
            require(entry[field] == sum(r[field] for r in rows), key)
        require(entry['liquidations'] == sum(len(r['liquidations']) for r in rows), key)
        require(entry['breaches'] == [r['case'] for r in rows if not r['stress_ok']], key)
        require(entry['untested'] == [r['case'] for r in rows if not r['coverage']], key)
    comparisons = read('results/transfer_comparisons.json')
    for name, n in [('census_8h_relative_to_2h', 112), ('gap_relative_to_F1_2h', 280)]:
        require(len(comparisons[name]) == n, name)
        for change in comparisons[name]:
            x, y = [groups[change['kind'], change[k]][change['arm']] for k in ('alternative', 'reference')]
            require(all(x[k] == y[k] for k in ('opening', 'anchor', 'asset', 'market_overlay_sha256')), name)
            for field, key in [('terminal_delta_bp', 'cumulative'), ('trough_return_delta_bp', 'trough'),
                               ('event_return_delta_bp', 'event_gain')]:
                close(change[field], 10000 * (x[key] - y[key]), name)
            close(change['end_nav_delta_usd'], x['end_nav'] - y['end_nav'], name)
    print(f'Checked {len(buckets)} stress groups and 392 paired transfer comparisons.')


def historical(groups):
    main = groups['history', 'base_2000000']
    require(main == read('results/historical.json'), 'all histories')
    summaries = {a: read('results/history_' + a + '.json') for a in ARMS}
    for table in ('periods', 'comparators'):
        expected = [dict(arm=a, name=k, **{j: scalar(x) for j, x in values.items()
                                           if j != 'stream_contributions'})
                    for a in ARMS for k, values in summaries[a][table].items()]
        require(expected == csv_rows('results/' + table + '.csv'), table)
    for a, record in summaries.items():
        r = main[a]
        require(r['opening'] == 2_000_000 and r['labels'] == 30504, a)
        for name, p in record['periods'].items():
            if p['disjoint']:
                continue
            for kind, prefix in [('strategy', ''), ('reserve', 'reserve_')]:
                ratio = p[prefix + 'ending_usd'] / p[prefix + 'opening_usd']
                close(ratio - 1, p[kind + '_cumulative'], name)
                close(ratio ** (8760 / p['labels']) - 1, p[kind + '_annualized'], name)
        for name, c in record['comparators'].items():
            close((r['end_nav'] / c['strategy_opening_usd']) ** (8760 / c['labels']) - 1,
                  c['strategy_growth'], name)
            close(10000 * (c['strategy_growth'] - c['benchmark_growth']), c['strategy_edge_bp'], name)
        close(r['growth'], record['periods']['full']['strategy_annualized'], a)
        close(r['end_nav'] / r['split'] - 1, r['extension'], a)
    with gzip.open(ROOT / 'results/equity.csv.gz', 'rt', newline='', encoding='utf-8') as stream:
        nav = list(csv.DictReader(stream))
    require(len(nav) == 30504 and all(i == int(r['hour']) for i, r in enumerate(nav)), 'equity clock')
    for arm in 'AB':
        values = [float(r['nav_' + arm.lower()]) for r in nav]
        close(values[-1], main[arm]['end_nav'], arm + ' ending')
        close(values[28382], main[arm]['split'], arm + ' split')
        high = worst = 0.0
        for value in values:
            high = max(high, value)
            worst = max(worst, 1 - value / high)
        close(worst, main[arm]['drawdown'], arm + ' drawdown')
        tickets = [r for r in csv_rows('verification/tickets.csv') if r['arm'] == arm]
        require(len(tickets) == main[arm]['signals'], arm + ' signals')
        close(math.fsum(float(x['filled']) for x in tickets), main[arm]['executed_eth'], arm + ' fills')
    print('Checked all four histories, comparator edges, period tables and A/B closing equity.')
    return summaries['A']['periods']['full']['reserve_annualized']


def decision(groups, reserve, fifth, reserve_fifth, ha, hb):
    record = read('results/decision.json')
    g = groups['history', 'base_2000000']
    a, b = g['A'], g['B']
    for arm in ARMS:
        require(numbers(g[arm]) == record['historical'][arm], arm)
    safe = True
    for (kind, _), rows in groups.items():
        if kind == 'sensitivity' or 'B' not in rows:
            continue
        row = rows['B']
        if (not row['fresh_safe'] or not row.get('stress_ok', True) or
                not row['coverage'] or row.get('selection_missing')):
            safe = False
        if kind != 'own' and set(row['liquidations']) - set(rows['A']['liquidations']):
            safe = False
    # Compare without a tolerance, matching the design's tie rule.
    rank = b['growth'] >= a['growth'] and b['end_nav'] >= a['end_nav']
    gates = dict(growth=rank,
                 exposure_all=b['risk'] <= 0.1 * a['risk'],
                 exposure_active=b['active_risk'] <= 0.1 * a['active_risk'],
                 total=b['deployment'] >= 0.95 * a['deployment'],
                 matched=b['matched'] >= 0.95 * a['matched'],
                 reserve_history=b['growth'] > reserve,
                 reserve_p5=fifth > reserve_fifth,
                 drawdown=b['drawdown'] <= a['drawdown'],
                 halt_paths=hb <= ha, safety=safe)
    require(record['gates'] == gates and all(gates.values()), 'ten primary tests')
    require(record['wealth'] == [a['end_nav'], b['end_nav']], 'terminal values')
    close(record['reserve'], reserve, 'reserve')
    reduction = 1 - b['risk'] / a['risk']
    close(record['risk_reduction'], reduction, 'risk')
    delta = b['end_nav'] - a['end_nav']
    share = (delta - (b['split'] - a['split'])) / delta
    print(f"Annualized after modeled costs: A {a['growth']:.4%}, B {b['growth']:.4%}, "
          f"change {(b['growth'] - a['growth']) * 10000:+.2f} bp.")
    print(f'Mean exposure reduction {reduction:.2%}. Ending gain over A ${delta:,.2f}. '
          f'The last 2,121 hours contributed {share:.2%} of the gain.')
    print('All ten conditions match. These checks use supplied measurements and flags. '
          'They do not replay orders or validate the underlying market data.')


def main():
    inventory()
    groups = load_cases()
    contrasts(groups)
    tail = paths(groups)
    stress(groups)
    reserve = historical(groups)
    decision(groups, reserve, *tail)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError) as error:
        sys.exit(f'CHECK FAILED: {error}')
