"""Independent clock, vintage, source and accounting checks for the fixed Study 1 inputs."""
from pathlib import Path
import sys, os, datetime as dt, json, csv, gzip, io, math, hashlib, collections
import numpy as np
from build import I, C as HIST, read, save, sha
w=Path(sys.argv[1]).resolve()
x=w/'updated'
o=w/'control'
out=w/'results'
v=out/'validation'
tables=out/'tables'
raw=x/'data/raw'
sys.path.insert(0,str(x/'study'))
from engine import constants as c, runner as rr, accounting as acc, data_io as di, panel as pp, scenarios as sc
assert os.environ['TZ']=='UTC'
assert sha(o/'study/engine/core.py')==sha(x/'study/engine/core.py')==sha(HIST/'study/engine/core.py')
T0=1687478400
P=2_000_000.
def utc(t):return dt.datetime.fromtimestamp(int(t),dt.timezone.utc).isoformat().replace('+00:00','Z')
def stamp(s):return dt.datetime.fromisoformat(s.replace("Z","+00:00")).replace(tzinfo=dt.timezone.utc).timestamp()
def label(i):return utc(T0+int(i)*3600)
def names(pre,size):
    lookup={i:k for k,i in vars(c).items() if k.startswith(pre) and type(i)==int}
    return [lookup[i] for i in range(size)]
def sha_array(a):return hashlib.sha256(a.tobytes()).hexdigest()
def dumpcsv(path,fields,rows):
    with open(path,'w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n'); writer.writerow(fields); writer.writerows(rows)
def dumpzip(path,fields,rows):
    with open(path,'wb') as b, gzip.GzipFile(filename='',mode='wb',fileobj=b,mtime=0,compresslevel=5) as z, io.TextIOWrapper(z,encoding='utf-8',newline='') as f:
        writer=csv.writer(f,lineterminator='\n'); writer.writerow(fields); writer.writerows(rows)
def load_run(q):
    y=q/'data/processed'
    p,a,b=(np.load(y/(k+'.npy')) for k in ('panel','slip_e','slip_b'))
    r=rr.run_base(P,panel=p,slip_e=a,slip_b=b)
    assert r.status==0
    nav=r.state_f[:,c.S_NAV]+r.state_f[:,c.S_NAVC]
    assert np.array_equal(nav,np.load(q/'reports/tables/nav_series_2m.npy'))
    f=P*np.cumprod(1+p[:,c.P_AAVE_G])
    assert np.array_equal(f,np.load(q/'reports/tables/floor_nav_series_2m.npy'))
    residual,by_balance,by_ledger=acc.reconcile(p,r.ovl,r.state_f,r.streams,P,0,len(nav))
    assert residual<=1e-8 and np.max(np.abs(nav-by_balance))<=1e-8
    return p,a,b,r,nav,f,by_balance,by_ledger
old,oa,ob,r0,n0,f0,_,_=load_run(o)
p,a,b,r,n,f,bal,lg=load_run(x)
N=len(n0); T=len(n)
assert (N,T)==(28383,30504)
assert np.array_equal(a,oa) and np.array_equal(b,ob)
hrs=T0+np.arange(T)*3600
fields=names('P_',c.NPANEL)
sf=names('S_',c.NSF)
si=names('SI_',c.NSI)
def differs(a,b):
    ids=np.flatnonzero(a!=b[:len(a)])
    return dict(count=len(ids),first=label(ids[0]) if len(ids) else None,last=label(ids[-1]) if len(ids) else None)
comparison={}
for key,headers,first,now in [('panel',fields,old,p),('balances',sf,r0.state_f,r.state_f),('counters',si,r0.state_i,r.state_i),('postings',c.STREAM_NAMES,r0.streams,r.streams)]:
    comparison[key]={k:differs(first[:,i],now[:,i]) for i,k in enumerate(headers)}
comparison['nav']=differs(n0,n)
comparison['reserve_baseline']=differs(f0,f)
comparison['every_changed_input']=[dict(utc=label(i),field=fields[j],control=float(old[i,j]),refreshed=float(p[i,j])) for i,j in zip(*np.where(old!=p[:N]))]
# Use V1 inputs for exactly the affected labels and check the whole historical trajectory.
# This is an identity check only, with no change to the reported run.
restore=p[:N].copy()
changed=old!=restore
restore[changed]=old[changed]
s=rr.run_base(P,panel=restore,slip_e=a,slip_b=b)
comparison['restored_byte_matches']={k:sha_array(getattr(r0,k))==sha_array(getattr(s,k)) for k in ('streams','state_f','state_i','final_f','final_i')}
assert all(comparison['restored_byte_matches'].values())
comparison['first_new_observation']=label(N)
save(v/'vintage_fields.json',comparison)
# Dollar attribution for the overlap, with both direct and path-dependent effects.
def info(nav,base):
    return {'ending_usd':float(nav[-1]),'gain_usd':float(nav[-1]-base),'start_usd':float(base),
            'return':float(nav[-1]/base-1),'annualized':float((nav[-1]/base)**(8760/len(nav))-1)}
windows={}
for key,nv,fv,rn,lo,hi in [('archived',n0,f0,r0,0,N),('refreshed_overlap',n,f,r,0,N),('extension',n,f,r,N,T),('full',n,f,r,0,T)]:
    begin=nv[lo-1] if lo else P
    strategy=info(nv[lo:hi],begin)
    floor=info(fv[lo:hi],fv[lo-1] if lo else P)
    flows={name:math.fsum(rn.streams[lo:hi,i]) for i,name in enumerate(c.STREAM_NAMES)}
    assert abs(math.fsum(flows.values())-strategy['gain_usd'])<1e-8
    windows[key]=dict(start=label(lo),end=label(hi-1),hours=hi-lo,strategy=strategy,reserve=floor,
          strategy_minus_reserve_return_bp=(strategy['return']-floor['return'])*1e4,
          ending_difference_usd=strategy['ending_usd']-floor['ending_usd'],streams_usd=flows)
windows['change_in_overlap_usd']={name:windows['refreshed_overlap']['streams_usd'][name]-windows['archived']['streams_usd'][name] for name in c.STREAM_NAMES}
windows['change_in_overlap_usd'].update(strategy=n[N-1]-n0[-1],reserve=f[N-1]-f0[-1])
windows['first_label']={'strategy_first_change':n[0]-P,'reserve_first_interest':f[0]-P,'strategy_accrual_intervals':T-1,'passive_accrual_intervals':T}
assert r.streams[0,c.ST_AAVE]==0 and r.streams[0,c.ST_STETH]==0
windows['last_label']=dict(zip(sf,map(float,r.final_f)))|dict(zip(si,map(int,r.final_i)))
windows['cash_and_inventory']={'wallet_eth_value':r.final_f[c.S_ETH_UNITS]*p[-1,c.P_SPOT_E],
    'wallet_btc_value':r.final_f[c.S_BTC_UNITS]*p[-1,c.P_SPOT_B],
    'venue_equity':r.final_f[c.S_VENUE_EQ],'reserve':r.final_f[c.S_RESERVE],
    'in_flight':sum(r.final_f[c.S_PEND0:c.S_PEND3+1]),
    'eth_short_notional':r.final_f[c.S_SHORT_E]*p[-1,c.P_PERP_E],
    'btc_short_notional':r.final_f[c.S_SHORT_B]*p[-1,c.P_PERP_B]}
save(v/'windows.json',windows)
def ledgerrows():
    for i in range(T):
        yield [label(i),n[i],f[i],bal[i],lg[i],*p[i],*r.state_f[i],*r.state_i[i],*r.streams[i]]
dumpzip(tables/'operating_ledger.csv.gz',['utc','nav','reserve_only','from_balances','from_postings']+fields+sf+si+c.STREAM_NAMES,ledgerrows())
dumpzip(v/'vintage_hourly.csv.gz',['utc','original_nav','refreshed_nav','original_reserve_only','refreshed_reserve_only','n_changed_inputs','n_changed_balances','n_changed_counters','n_changed_postings'],
         zip(map(label,range(N)),n0,n[:N],f0,f[:N],changed.sum(1),(r0.state_f!=r.state_f[:N]).sum(1),(r0.state_i!=r.state_i[:N]).sum(1),(r0.streams!=r.streams[:N]).sum(1)))
print('Comparison complete',comparison['nav'],windows['change_in_overlap_usd']['strategy'],flush=True)
# Full source-clock checks. No new portfolio assumptions.
def rates():
    stats={}; series={}
    for path in sorted((raw/'defillama').glob('*.json')):
        data=[i for i in read(path)['data'] if i.get('apy') is not None]
        dates=np.array([stamp(v['timestamp']) for v in data])
        # Engine truncates subsecond times to whole seconds before strict-prior lookup.
        pos=np.searchsorted(dates,hrs,side='left')-1
        assert np.array_equal(pos,np.searchsorted(dates.astype('int64'),hrs,side='left')-1)
        valid=pos>=0
        delta=(hrs[valid]-dates[pos[valid]])/3600
        values=np.array([float(i["apy"])/100 for i in data])
        series[path.stem]=np.where(valid,np.power(1+values[pos],1/8760)-1,np.nan)
        stats[path.stem]=dict(first_eligible_label=label(np.flatnonzero(valid)[0]),last_source_time=data[-1]['timestamp'],
                nonzero_reward_snapshots=sum(bool(i.get('apyReward')) for i in data),
                generic_differs_from_base=sum(i['apy']!=i.get('apyBase') for i in data),
                eligible_hours=int(valid.sum()),missing_base=sum(i.get('apyBase') is None for i in data),
                max_available_age_hours=float(delta.max()),available_age_over_24h=int((delta>24).sum()),
                note="Availability of this source. Bridged USDC ceases to be used at native cutover.")
    active=np.where(np.isnan(series['aave_v3_arbitrum_usdc_native']),series['aave_v3_arbitrum_usdce'],series['aave_v3_arbitrum_usdc_native'])
    assert np.array_equal(active,p[:,c.P_AAVE_G])
    assert np.array_equal(series['lido_steth'],p[:,c.P_STETH_G])
    for key,source in [('sdai','sky_sdai'),('susde','ethena_susde')]:
        assert np.array_equal(series[source],np.load(x/f'data/processed/bench_{key}_g.npy'),equal_nan=True)
    return stats
checks={'yields':rates(),'daily':{},'funding':{},'benchmark_intersections':{}}
for coin,perp,spot,fund,oi in [('ETH',c.P_PERP_E,c.P_SPOT_E,c.P_FUND_E,c.P_OI_E),('BTC',c.P_PERP_B,c.P_SPOT_B,c.P_FUND_B,c.P_OI_B)]:
    data=read(raw/f'hyperliquid/funding_{coin}.json')
    grid={row["time"]//3600000*3600:row for row in data}
    candles={row[0]+3600:row[4] for row in read(raw/f'coinbase/candles1h_{coin}USD.json')}
    jt=[]; stale=[]; last=float(grid[T0-3600]['premium'])
    for i,h in enumerate(hrs):
        if h in grid:
            rate=float(grid[h]['fundingRate']);last=float(grid[h]['premium']);jt.append(int(grid[h]['time']-1000*h))
        else:
            rate=0;stale.append(label(i))
        assert p[i,spot]==candles[h] and p[i,fund]==rate and p[i,perp]==p[i,spot]*(1+last)
    checks['funding'][coin]=dict(payment_count=len(jt),min_jitter_ms=min(jt),max_jitter_ms=max(jt),over_minute=sum(t>60000 for t in jt),
          missing_utc=stale,first_payment_ms=grid[T0]['time'],last_payment_ms=grid[int(hrs[-1])]['time'],last_spot_open_s=int(hrs[-1])-3600)
    liq=read(raw/'hl_stats/liquidity_by_coin.json')['chart_data'][coin]
    oirows=[y for y in read(raw/'hl_stats/open_interest.json')['chart_data'] if y['coin']==coin]
    day=(hrs//86400-1)*86400
    for name,rows in [('depth',liq),('open_interest',oirows)]:
        dates=np.array([int(stamp(v['time'])) for v in rows])
        k=dates.searchsorted(hrs-86400,side='right')-1
        assert np.all(k>=0)
        if name=='depth':
            assert np.array_equal(k,p[:,c.P_DEPTH_DAY])
        else:
            assert np.array_equal(np.array([z['open_interest'] for z in rows])[k],p[:,oi])
        checks['daily'][coin+'_'+name]=dict(last_raw=utc(dates[-1]),latest_age_h=int((hrs[-1]-dates[k[-1]])//3600),
            prior_date_missing=int((dates[k]<day).sum()),legacy_flag=int((hrs>dates[-1]+172800).sum()),
            extension_carry=int((dates[k][N:]<day[N:]).sum()))
    dd={int(stamp(v['time'])):float(v['mid_price']) for v in liq}
    pairs=[]
    for i in range(1,T-23,24):
        d=int(hrs[i]-3600)
        if d not in dd or p[i:i+24,c.P_STALE].any():continue
        model=math.fsum(p[i:i+24,perp])/24
        pairs.append((utc(d)[:10],dd[d],model,1e4*(model/dd[d]-1)))
    dumpcsv(v/f'daily_mid_{coin}.csv',['utc_date','source_mid','mean_hourly_proxy','difference_bp'],pairs)
    errs=np.array([z[-1] for z in pairs])
    checks['daily'][coin+'_mid']=dict(n=len(pairs),first=pairs[0][0],last=pairs[-1][0],rmse_bp=float(np.sqrt(np.mean(errs**2))),
                max_abs_bp=float(abs(errs).max()),worst_day=pairs[int(abs(errs).argmax())][0])
for row in csv.DictReader(open(tables/'benchmarks.csv')):
    k=row['benchmark']
    source={'tbill_bey':'tbill','aave_usdc':'aave','floor_composite_50steth_50zero':'steth'}.get(k,k)
    growth=np.load(x/f'data/processed/bench_{source}_g.npy')
    if k.startswith('floor_composite'):growth=growth*.5
    i=int(row['start_hour_idx'])
    assert np.all(np.isnan(growth[:i])) and np.all(np.isfinite(growth[i:])) and T-i==int(row['hours'])
    benchmark=math.expm1(math.fsum(math.log1p(y) for y in growth[i:])*8760/(T-i))
    strategy=(n[-1]/(n[i-1] if i>0 else P))**(8760/(T-i))-1
    assert abs(float(row['strategy_edge_bps'])-(strategy-benchmark)*10000)<1e-5
    checks['benchmark_intersections'][k]=dict(first=label(i),last=label(T-1),hours=T-i,strategy=strategy,comparator=benchmark,edge_bp=(strategy-benchmark)*1e4)
save(v/'source_clock.json',checks)
print('Independent source checks complete',flush=True)
# Physical truncation of every time series used by the registry. Never touch inputs.
from build import tree
from unittest.mock import patch
def truncate(m):
    dest=w/'prefix'/str(m)
    dest.mkdir(parents=True,exist_ok=True)
    tlast=T0+(m-1)*3600
    def put(rel,obj):
        z=dest/rel;z.parent.mkdir(exist_ok=True,parents=True)
        z.write_text(json.dumps(obj,separators=(',',':'),allow_nan=False))
    for file in sorted(raw.glob('*/*.json')):
        rel=file.relative_to(raw)
        folder=rel.parts[0]
        if folder in ('bridge','census') or file.name=='meta.json':continue
        src=read(file)
        if folder=='hyperliquid' and 'funding' in file.name:
            obj=[z for z in src if z['time']<(tlast+3600)*1000]
        elif folder=='hyperliquid':
            obj=[z for z in src if z['t']<tlast*1000]
        elif folder=='coinbase':
            obj=[z for z in src if z[0]<tlast]
        elif folder=='hl_stats':
            data=src['chart_data']
            def rows(a):return [z for z in a if stamp(z['time'])<=tlast-86400]
            obj={'chart_data':{q:rows(data[q]) for q in ('ETH','BTC')} if isinstance(data,dict) else rows(data)}
        elif folder=='defillama':
            obj={'data':[z for z in src['data'] if stamp(z['timestamp'])<tlast]}
        else:raise ValueError(rel)
        put(rel,obj)
    (dest/'fred').mkdir(exist_ok=True)
    rows=list(csv.reader((raw/'fred/DTB3.csv').read_text().splitlines()))
    dumpcsv(dest/'fred/DTB3.csv',rows[0],[z for z in rows[1:] if stamp(z[0])<=tlast-86400])
    with patch.object(di,'RAW',str(dest)),patch.object(pp,'PROC',str(dest/'panel')):
        q,idx=pp.build_panel(verbose=False)
    assert len(q)==m and np.array_equal(q,p[:m])
    for key in ('regimes','bench_aave_g','bench_sdai_g','bench_steth_g','bench_tbill_g','bench_susde_g'):
        assert np.array_equal(np.load(dest/'panel'/(key+'.npy')),np.load(x/'data/processed'/(key+'.npy'))[:m],equal_nan=True),key
    rs=rr.run_base(P,panel=q,slip_e=np.load(dest/'panel/slip_e.npy'),slip_b=np.load(dest/'panel/slip_b.npy'))
    assert rs.status==0
    for name in ('streams','state_f','state_i'):
        assert sha_array(getattr(rs,name))==sha_array(getattr(r,name)[:m])
    return dict(last=label(m-1),hours=m,passed=True,state_f=sha_array(rs.state_f),state_i=sha_array(rs.state_i),postings=sha_array(rs.streams))
save(v/'prefix_tests.json',[truncate(i) for i in [4000,12000,20000,N]])
print('Four raw history truncation tests complete',flush=True)
# Route. Reproduce the archived quantile calculation and also check the discrete
# inverse CDF for the finite-sample upper bound, which interpolated quantiles can understate.
credit=np.array([z['credit_latency_s'] for z in read(raw/'bridge/deposit_credit_lineage_v2.json')['samples']])
gaps=np.array([g for z in read(raw/'bridge/block_gap_samples.json')['windows'] for g in z['consecutive_gaps_s']])
assert len(credit)==182 and len(gaps)==900
def quant(arr,q):return float(np.quantile(arr,q,method='inverted_cdf'))
route={}
c1=collections.Counter(map(int,gaps))
pmf=collections.Counter()
for one,u in sorted(c1.items()):
    for two,y in sorted(c1.items()):
        for z in credit:pmf[10+one+two+float(z)]+=u*y
def conv(q):
    total=sum(pmf.values());partial=0
    for val,nw in sorted(pmf.items()):
        partial+=nw
        if partial>=q*total:return val
z=read(tables/'route_latency.json')['composition']
for k in (50,95,99):
    q=k/100
    u=1-(1-q)/3
    rq=10+2*quant(gaps,u)+quant(credit,u)
    route[str(k)]={'redemption_proxy':5+float(np.quantile(gaps,q)),
            'transfer_proxy':5+float(np.quantile(gaps,q)),
            'conditional_credit':float(np.quantile(credit,q)),
            'independent_composition':conv(q),'discrete_dependence_bound':rq,
            'v1_interpolated_sum':float(10+2*np.quantile(gaps,u)+np.quantile(credit,u))}
    assert abs(conv(q)-z['independence_estimate_s']['p'+str(k)])<1e-8
    if k>=95:assert abs(route[str(k)]['v1_interpolated_sum']-z['dependence_robust_bound_s'][f'q{k}_bound'])<1e-8
save(v/'timing_seconds.json',route)
# Anchors and stress disposition. Enumerate skipped/merged historical requests too.
stress=list(csv.DictReader(open(tables/'stress_battery.csv')))
anchors=read(tables/'stress_anchors.json')
ex=read(tables/'historical_extremes.json')
anchor_note=[]
for width,z in sorted(ex.items()):
    for direction,q in sorted(z.items()):
        pos=max(1,q['start_hour']-1)
        key=f'pre_extreme_{width}_{direction}'
        anchor_note.append([key,pos,label(pos),anchors.get(str(pos),'none'),('excluded by end rule' if pos>=T-194 else 'selected' if anchors.get(str(pos))==key else 'merged')])
dumpcsv(v/'extreme_dates.csv',['anchor','index','hour','entered_as','status'],anchor_note)
states=[]
for h,txt in sorted(anchors.items(),key=lambda z:int(z[0])):
    i=int(h)
    notion=r.state_f[i,c.S_SHORT_E]*p[i,c.P_PERP_E]+r.state_f[i,c.S_SHORT_B]*p[i,c.P_PERP_B]
    states.append([i,label(i),txt,n[i],notion,r.state_f[i,c.S_VENUE_EQ],float(sc.margin_headroom(r,p)[i])])
dumpcsv(v/'anchor_states.csv',['anchor','time','reason','nav','short_usd','venue','headroom_per_short'],states)
groups={}
for fam in sorted({s['family'] for s in stress}):
    cases=[s for s in stress if s['family']==fam]
    def total(k):return sum(int(q[k]) for q in cases)
    def worst(k):return max(float(q[k]) for q in cases)
    danger=min(cases,key=lambda s:float(s['loss_trough_frac']))
    groups[fam]=dict(rows=len(cases),worst=float(danger['loss_trough_frac']),worst_case=danger['scenario'],
         worst_anchor=label(danger['anchor_used']),worst_path=danger['route_path'],halt_events=total('halts'),rearms=total('rearms'),
         shifts=sum(z['anchor_requested']!=z['anchor_used'] for z in cases),failed_attempts=total('topup_failures_actual'),
         horizon_complete=total('coverage_complete'),liquidations=total('liquidations'),row_gates=total('certification_gate_ok'),
         trims=total('trims'),max_balance_error=worst('reconciliation_resid'),max_conservation_error=worst('conservation_gap_usd'),
         anchor_caps=total('lb_cap_ok'),max_fresh_state_excess=worst('max_lb_facing_excess_usd'))
    if fam=='F4':
        groups[fam]['smallest_bound_slack']=min(float(y['lb_anchor_frac'])+min(float(y['loss_trough_frac']),float(y['loss_end_frac'])) for y in cases)
    if fam=='F5':
        groups[fam]['highest_depeg_amplification']=max(float(t['depeg_amplification']) for t in cases if t['depeg_amplification'])
save(v/'family_checks.json',groups)
events=[]
for ev in read(I/'registry/census.json')['events']:
    rows=[t for t in stress if t['scenario'].startswith('F8_census_'+ev['id']+'_')]
    assert len(rows)==(2 if ev['eligible'] else 0)
    events.append([ev['id'],ev['group'],ev['start_utc'],label(ev['index']),label(ev['index']+1),ev['available_hours']-1,len(rows),ev['basis']])
dumpcsv(v/'event_selection.csv',['candidate','group','notice_or_incident_time','end_of_anchor','first_simulated_hour','hours_after_anchor','cases','reason'],events)
print('Stress and route checks complete',flush=True)
