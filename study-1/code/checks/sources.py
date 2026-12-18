"""Round 2. Reconcile the pinned notices and D6 fields without changing the engine."""
import bisect
import csv
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
E = ROOT / 'inputs/evidence'
V = Path(sys.argv[1]) / 'results/validation'


def read(f):
    return json.loads(f.read_bytes())


def rows(f):
    opener = gzip.open if f.suffix == '.gz' else open
    with opener(f, 'rt', newline='') as h:
        yield from csv.DictReader(h)


def write(name, records):
    with (V / name).open('w', newline='') as h:
        writer = csv.DictWriter(h, fieldnames=list(records[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)


def stamp(s):
    d = datetime.fromisoformat(s)
    assert d.tzinfo == timezone.utc
    return d


def label(d):
    return d.isoformat().replace('+00:00', 'Z')


def notices(split, gaps):
    """Match every saved feed item to the registered selection, including exclusions."""
    inc = read(E / 'documents/F8_HL_incidents.json')['incidents']
    mnt = read(E / 'documents/F8_HL_maintenance.json')['scheduled_maintenances']
    fixed = {row['candidate']:row for row in rows(V / 'event_selection.csv')}
    reasons = {
        '263jxwxh99dq': 'Historical candle display issue',
        '79w65yc2jn81': 'API congestion. Update text specifies separate windows',
        'cm489szf1ksl': 'Network upgrade adjacent to a missing funding hour. Cause unverified',
        '0crw4f9jxrpc': 'API webserver issue',
        'hdvwv9zqrct2': 'Network outage identified as maintenance',
        'jd52mpd0ws4s': 'Network overload. Update text says 17:26–17:29 UTC',
        '5bwjy5z1txyd': 'Network outage',
        'pp8550np7smv': 'Frontend connectivity issue',
        'vh0s9d97kydb': 'Network outage during a load spike',
    }
    crosswalk = []
    used = set()
    for item in inc + mnt:
        ident = item['id']
        scheduled = 'scheduled_for' in item and item['scheduled_for'] is not None
        clock = item['scheduled_for'] if scheduled else item['created_at']
        pre = stamp(clock) < split
        key = ''
        remark = ''
        if scheduled:
            if pre:
                decision = 'excluded'
                remark = 'Before split. Only inherited dates retained for this interval'
            else:
                key = 'upgrade_' + ident
                assert stamp(fixed[key]['notice_or_incident_time']) == stamp(clock)
                decision = 'tested' if int(fixed[key]['cases']) else 'insufficient horizon'
                remark = 'Extension schedule. No measured credit delay inferred'
        elif ident == 'fmfb75vvg4jc':
            assert pre
            key = 'hl_api_outage_20250730'
            msg = item['incident_updates'][0]
            assert 'between 14:10 and 14:47 UTC' in msg['body']
            assert stamp(msg['display_at']) == stamp(clock)
            incident_floor = stamp(clock).replace(minute=0, second=0, microsecond=0)
            anchor = stamp(fixed[key]['end_of_anchor'])
            offset = (anchor-incident_floor).total_seconds()/3600
            decision = 'inherited anchor only'
            remark = ('Update gives 14:10–14:47 UTC. Inherited hourly anchor is '
                      f'{offset:g} hours later than the floored incident. No replay on the official date')
        else:
            assert pre
            decision = 'excluded'
            remark = reasons[ident] + '. Before split and outside the inherited list'
            if ident == 'cm489szf1ksl':
                assert '2024-08-15T13:00:00Z' in gaps
        selected = fixed.get(key, {})
        if key:
            assert key not in used
            used.add(key)
        crosswalk.append(dict(
            source='maintenance' if scheduled else 'incident', id=ident, name=item['name'],
            impact=item['impact'], created_at=item['created_at'], started_at=item['started_at'],
            resolved_at=item.get('resolved_at'), scheduled_for=item.get('scheduled_for'),
            period='overlap' if pre else 'extension', decision=decision, candidate=key,
            registered_anchor=selected.get('end_of_anchor',''),
            first_simulated_hour=selected.get('first_simulated_hour',''),
            tested_cases=int(selected.get('cases',0)), reason=remark))
    assert len({r['id'] for r in crosswalk}) == len(inc)+len(mnt)
    assert used == {k for k in fixed if k.startswith('upgrade_')} | {'hl_api_outage_20250730'}
    pre_m = sum(r['source']=='maintenance' and r['period']=='overlap' for r in crosswalk)
    missing = [v for v in fixed.values() if not int(v['cases'])]
    assert len(missing)==1 and missing[0]['candidate'].startswith('upgrade_')
    write('notice_reconciliation.csv', sorted(crosswalk, key=lambda a:a['scheduled_for'] or a['created_at']))
    return dict(incidents=len(inc),pre_incidents_outside_list=len(inc)-1,
                maintenance=len(mnt),pre_maintenance=pre_m,extension_maintenance=len(mnt)-pre_m,
                major_pre_incidents=sum(r['impact']=='major' for r in inc),
                registered=len(fixed),eligible=len(fixed)-len(missing),last_hours=int(missing[0]['hours_after_anchor']),
                inherited=sum(v['group']=='inherited' for v in fixed.values()),
                registered_anchor=label(anchor),official_floor=label(incident_floor),difference_hours=offset)


def reserve(windows):
    ledger = list(rows(V.parent/'tables/operating_ledger.csv.gz'))
    times = [stamp(q['utc']) for q in ledger]
    split = windows['refreshed_overlap']['hours']
    assert times[split] == stamp(windows['extension']['start'])
    n = len(ledger)
    def lookup(pool):
        records = [r for r in read(E / f'support/normalized/defillama/aave_v3_arbitrum_{pool}.json')['data']
                   if r['apy'] is not None]
        dates = [stamp(r['timestamp']) for r in records]
        assert dates == sorted(set(dates))
        return [records[k-1] if (k:=bisect.bisect_left(dates,h)) else None for h in times]
    native = lookup('usdc_native')
    bridged = lookup('usdce')
    start = next(t for t,x in enumerate(native) if x)
    active = [a or b for a,b in zip(native,bridged)]
    assert all(active) and all(native[start:]) and n==windows['full']['hours']
    assert all(stamp(z['timestamp'])<t and z['apyBase'] is not None for t,z in zip(times,active))
    # Confirm the reference clock and rate from every recorded accrual.
    for z,record in zip(active,ledger):
        assert abs(math.expm1(math.log1p(z['apy']/100)/8760)-float(record['P_AAVE_G'])) < 3e-16

    def floor(field):
        growth=math.fsum(math.log1p(z[field]/100) for z in active)
        return dict(annualized=math.expm1(growth/n),
                    end_usd=windows['full']['reserve']['start_usd']*math.exp(growth/8760))
    generic,base=floor('apy'),floor('apyBase')
    assert abs(generic['end_usd']-float(ledger[-1]['reserve_only'])) < 1e-5
    def snap(k):
        z=native[k]
        return dict(snapshot=z['timestamp'],first_applied=label(times[k]),tvl_usd=z['tvlUsd'],apy_pct=z['apy'])
    low=min(range(start,n),key=lambda j:native[j]['tvlUsd'])
    thresholds=[100_000,2_000_000,5_000_000]
    counts=[dict(threshold_usd=u,hours=sum(z['tvlUsd']<u for z in native[start:])) for u in thresholds]
    requests = {int(m['t']): float(m['margin_target']) - float(m['venue_before_request']) - float(m['netted_pending'])
                for m in rows(V.parent/'checks/updated/capacity_hourly.csv.gz')
                if m['asset']=='ETH' and int(m['nav0'])==int(windows['full']['strategy']['start_usd'])}
    assert len(requests)==n
    # Compare each modeled top-up separately with the strictly prior observed value.
    # No sequential consumption or live execution is inferred from a snapshot.
    pulls=[]
    seen={}
    for k in range(start,n):
        z=native[k]
        group=seen.setdefault(z['timestamp'],dict(**snap(k),last_applied='',hours=0,
            base_pct=z['apyBase'],reward_pct=z.get('apyReward'),topups=0,above_snapshot=0))
        group['last_applied']=label(times[k])
        group['hours']+=1
        cur,prev=ledger[k],ledger[k-1]
        nt=int(cur['SI_TOPUP'])-int(prev['SI_TOPUP'])
        assert nt in (0,1)
        if nt:
            size=float(cur['S_VENUE_EQ'])-float(prev['S_VENUE_EQ'])-math.fsum(
                float(cur[key]) for key in ('funding','price_perp','perp_fees','slippage'))
            assert size>0 and abs(requests[k]-size)<1e-7
            group['topups']+=1
            group['above_snapshot']+=int(size>z['tvlUsd'])
            if k>=split:
                pulls.append(dict(label_utc=label(times[k]),prior_snapshot=z['timestamp'],
                                  tvl_usd=z['tvlUsd'],request_usdc=size,exceeds=int(size>z['tvlUsd'])))
    assert len(pulls)==int(ledger[-1]['SI_TOPUP'])-int(ledger[split-1]['SI_TOPUP'])
    write('reserve_native_observations.csv',list(seen.values()))
    write('reserve_extension_requests.csv',pulls)
    # The six-day interval is a retrospective check of the review comment.
    # Also show the complete extension to avoid making it a selected benchmark.
    left=times.index(stamp('2026-11-16T00:00:00Z'))
    right=times.index(stamp('2026-11-22T00:00:00Z'))
    actual=float(ledger[right-1]['reserve_only'])-float(ledger[left-1]['reserve_only'])
    low_ext=[g for g in seen.values() if stamp(g['first_applied'])>=times[split] and g['tvl_usd']<thresholds[0]]
    return dict(active_native_hours=n-start,all_hours=n,cutover=snap(start),minimum=snap(low),
        below=counts,generic=generic,base_only=base,
        generic_minus_base_bp=(generic['annualized']-base['annualized'])*10000,
        generic_minus_base_end_usd=generic['end_usd']-base['end_usd'],
        reward_hours=sum(bool(z['apyReward']) for z in native[start:]),
        reward_snapshots=sum(bool(z['reward_pct']) for z in seen.values()),
        native_snapshots=len(seen),extension_below_100k=low_ext,extension_topups=len(pulls),
        extension_exceedances=sum(m['exceeds'] for m in pulls),
        six_day_window=dict(first=label(times[left]),last=label(times[right-1]),hours=right-left,
             comparator_interest=actual,share_of_extension=actual/windows['extension']['reserve']['gain_usd']),
        convention='Strictly prior snapshots. Base-only and generic use identical decompounding and clock. No change to either simulated book.')


if __name__=='__main__':
    clock=read(V/'source_clock.json')
    windows=read(V/'windows.json')
    assert clock['funding']['ETH']['missing_utc']==clock['funding']['BTC']['missing_utc']
    clock['notice_coverage']=notices(stamp(windows['extension']['start']),clock['funding']['ETH']['missing_utc'])
    clock['reserve_diagnostics']=reserve(windows)
    (V/'source_clock.json').write_text(json.dumps(clock,sort_keys=True,indent=2,allow_nan=False)+'\n')
    print('Reconciled the two saved notice feeds, D6 source clock and reserve-only rate fields.')
