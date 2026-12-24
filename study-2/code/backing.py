"""Inspect all positive closing D09 flags above the eligibility threshold. Read saved data only."""
from pathlib import Path
import json,sys,itertools,csv,hashlib,os
from datetime import datetime,timezone
import numpy as np

def examine(cold,read,dest):
    source=cold/'evidence'
    names=json.loads((source/'columns.json').read_text())['trace']
    base=np.load(cold/'updated/data/processed/panel.npy')
    starts=np.loadtxt(cold/'results/checks/updated/f7_block_starts.csv',delimiter=',',skiprows=1,dtype=np.int64)
    results=[]
    with (source/'cases.jsonl').open() as records,(read/'tables/measurements.jsonl').open() as rows:
        for line1,line2 in itertools.zip_longest(records,rows):
            info,r=json.loads(line1),json.loads(line2)
            assert all(info[k]==r[k] for k in ('kind','arm','case'))
            if not r['material_principal_gap']:
                continue
            assert r['kind']=='path'
            j=int(r['case'][3:])
            indices=((starts[j,1:,None]+np.arange(168))%len(base)).ravel()[:len(base)]
            assert hashlib.sha256(indices.tobytes()).hexdigest()==info['meta']['index']
            vs=base[:,0]
            growth=np.r_[1.,vs[1:]/vs[:-1]][indices]
            growth[0]=1.
            price=vs[0]*np.cumprod(growth)
            file=source/'cases'/info['file']
            assert hashlib.sha256(file.read_bytes()).hexdigest()==info['payload']
            with np.load(file) as a:
                f,x,tape=a['f'],a['trace'],a['fills']
            get=lambda k:x[:,names.index(k)]
            diff=(f[:,4]-x[:,1])-(f[:,2]-x[:,0])
            d=diff*price
            assert np.array_equal(d,get('raw_backing_usd'))
            hit=d>1e-8
            assert hit.sum()==r['material_principal_gap']
            t=np.arange(len(d))
            midnight=hit&(t%24==0)
            assert not get('signal')[hit].any()
            # Eligibility is checked at authorization and immediately before
            # each execution. Preserve all closing flags, including crossings.
            executed=get('filled')
            prior=get('raw_at_attempt')
            assert np.all(prior[executed>0]<=1e-8)
            crossings=[]
            for k in np.flatnonzero(hit & (executed>0)):
                signal=k-k%24
                size=executed[k]
                assert get('signal')[signal]>=size and d[signal]<=1e-8
                fills=tape[tape[:,0]==k]
                assert fills[-1,1]==8 and fills[-1,4]==size
                ordinary=fills[:-1]
                assert np.all(ordinary[:,1]==1) and np.all(ordinary[ordinary[:,2]==0,4]>=0)
                se=f[k-1,4]
                for trade in ordinary:
                    if trade[2]==0:
                        se+=trade[4]
                h=x[k-1,1]
                u,w=f[k,2],x[k,0]
                raw=((se-h)-(u-w))*price[k]
                assert raw==prior[k] and se+size==f[k,4] and h+size==x[k,1]
                assert size<=min(w-h,u-se) and x[k,1]<=w and f[k,4]<=u
                assert np.all(get('signal')[k:k+1]==0.)
                crossings.append(dict(t=int(k),signal_t=int(signal),at_signal=float(d[signal]),
                   before=float(raw),close=float(d[k]),size=float(size),actual_surplus_eth=float(u-f[k,4]),
                   reward_surplus_eth=float(w-x[k,1]),before_se=float(se),before_h=float(h),
                   eligible_ceiling=float(min(w-h,u-se)),unit_change=float(diff[k]-raw/price[k])))
            assert not get('gross_excess_usd').any()
            if r['arm'] in 'BD':
                assert get('missed')[midnight].all()
            results.append(dict(case=r['case'],arm=r['arm'],flagged=int(hit.sum()),
                first=int(t[hit][0]),last=int(t[hit][-1]),maximum_d_usd=float(d.max()),
                maximum_ordinary_excess_eth=float(diff[hit].max()),
                minimum_total_spot_minus_short_eth=float((f[:,2]-f[:,4])[hit].min()),
                midnight_flags=int(midnight.sum()),missed_on_flags=int(get('missed')[midnight].sum()),
                explicit_cancellations=int((get('cancel_reason')==7).sum()),
                closing_crossings=crossings,gross_overcredit=float(get('gross_excess_usd').sum())))
    with dest.open('x') as out:
        json.dump(results,out,sort_keys=True,indent=2)
        out.write('\n')
    assert json.loads(dest.read_text())==results
    for arm in 'ABCD':
        items=[r for r in results if r['arm']==arm]
        if items:
            print(arm,len(items),sum(z['flagged'] for z in items),sum(z['midnight_flags'] for z in items),
                  sum(z['missed_on_flags'] for z in items),sum(z['explicit_cancellations'] for z in items),
                  max(z['maximum_d_usd'] for z in items),max(z['maximum_ordinary_excess_eth'] for z in items),
                  min(z['minimum_total_spot_minus_short_eth'] for z in items))
    print(datetime.now(timezone.utc).isoformat(),hashlib.sha256(dest.read_bytes()).hexdigest())
if __name__=='__main__':
    os.umask(0o077)
    if sys.flags.optimize:
        raise RuntimeError('assertions required')
    examine(*(Path(p) for p in sys.argv[1:]))
