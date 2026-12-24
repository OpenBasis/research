"""Read-only cross-check of actual tickets, OI, paid routes, historical controls and outputs."""
import sys, json, csv, math
from pathlib import Path
from build import HERE,digest,dump,verify,configure,now
from measure import line_when_ready

def run(work,out):
    out.mkdir(exist_ok=False)
    configure(out)
    import numpy as np
    folder=work/'evidence'
    names=json.loads((folder/'columns.json').read_text())['trace']
    panel=np.load(work/'updated/data/processed/panel.npy')
    verify(panel.shape==(30504,13),'coverage')
    worst=0.
    first=[]
    with (out/'tickets.csv').open('x',newline='') as ticket_file,(out/'protocol.jsonl').open('x') as f, \
            (folder/'cases.jsonl').open() as src:
        tw=csv.writer(ticket_file,lineterminator='\n')
        tw.writerow(['case','arm','signal_t','W','H','Ue','Se','ceiling','resolved_at','attempted','capped',
                     'submitted','filled','unfilled_on_attempt','canceled_incl_unfilled','expired','outstanding',
                     'reason','mask','raw_principal_d','posted_room','clip_room','OI_room','band_room','share_room'])
        serial=0
        while True:
            pos=src.tell()
            if not src.readline() and (work/'manifest.json').exists():
                break
            src.seek(pos)
            try:
                e=line_when_ready(src,work)
            except ValueError:
                if json.loads((work/'execution.json').read_text()).get('success') and src.tell()==pos:
                    break
                raise
            serial+=1
            path=folder/'cases'/e['file']
            verify(digest(path)==e['payload'],'payload')
            with np.load(path) as ar:
                x=ar['trace']
                fills=ar['fills']
                state=ar['f']
                old=ar['open_extra']
                p=ar['params']
                st=ar['streams']
                op=ar['open_f']
            idx=lambda k:x[:,names.index(k)]
            t=np.arange(e['beg'],e['end'])
            name,arm=e['case'],e['arm']
            # Paired/own shock factors change marks, never chronological USD open interest.
            pre=np.r_[old[2],x[:-1,2]]
            new=idx('signal')
            tried=idx('attempted')
            executed=idx('filled')
            canceled=idx('cancelled')
            expired=idx('expired')
            verify(np.all((new==0.)|(t%24==0)) and np.all((expired==0.)|(t%24==0)),'ticket clock')
            verify(np.all((expired==0.)|(expired==pre)) and np.all((tried==0.)|(tried==pre)),'identity')
            verify(np.all((tried==0.)|(idx('current_signal_id')==t-t%24+1)),'signal id')
            verify(np.allclose(pre+new-executed-canceled-expired,x[:,2],rtol=0.,atol=1e-13),'ticket balances')
            eligible=new>0.
            offered=np.maximum(0.,np.minimum(x[:,0]-x[:,1],state[:,2]-state[:,4]))
            verify(np.array_equal(new[eligible],offered[eligible]) and np.all(idx('raw_backing_usd')[eligible]<=1e-8),'ceiling')
            verify(np.all(idx('raw_at_attempt')[tried>0.]<=1e-8),'eligibility')
            h=executed>0
            verify(np.array_equal(executed,idx('submitted')) and np.all((executed<=tried)&(executed<=idx('capped'))),'size')
            trades=fills[fills[:,1]==8]
            verify(np.array_equal(t[h],trades[:,0]) and np.array_equal(executed[h],trades[:,4]) and
                   np.all(trades[:,3]==0.) and np.all(trades[:,6]>=10.),'hedge execution')
            verify(np.all((idx('C4')[h]==0.)&(idx('C5_pair')[h]==0.)&(idx('C5_spot')[h]==0.)&
                          (idx('sell_e')[h]==0.)&(idx('cover')[h]==0.)),'priority')
            for key in ['posted_room','oi_room','band_room','share_room','clip_room']:
                verify(np.all(trades[:,6]<=idx(key)[h]),'fill exceeds '+key)
            verify(np.all(state[h,4]<=state[h,2]) and np.all(x[h,1]<=x[h,0]),'unbacked short')
            rounding=0.
            for j,suffix in enumerate(['e','b']):
                oi=panel[t,8+j]*p[4]
                raw=idx('raw_'+suffix)
                want=idx('want_'+suffix)
                verify(np.all(want<=oi) and np.all(want<=raw),'wish cap')
                delta=idx('execution_d_usd_'+suffix)
                verify(np.all(abs(delta)<=p[5]),'preconversion clip')
                gross=idx('buy_'+suffix)+idx('sell_'+suffix)
                rounding=max(rounding,float(np.max(gross-p[5])))
                verify(rounding<=1e-8,'inherited ordinary conversion residual')
                if j==0:
                    verify(np.all(gross[h]+trades[:,6]<=p[5]),'shared gross clip')
            if e['kind']=='history':
                for j in np.flatnonzero(new):
                    k=np.flatnonzero((canceled+executed+expired)[j+1:j+25]>0.)
                    m=j+1+k[0] if k.size else len(x)-1
                    outstanding=0. if k.size else x[m,2]
                    verify(abs(new[j]-executed[m]-canceled[m]-expired[m]-outstanding)<=1e-13,'daily closure')
                    tw.writerow([name,arm,j,*x[j,:2],*state[j,[2,4]],new[j],m,tried[m],idx('capped')[m],
                       idx('submitted')[m],executed[m],idx('rejected')[m],canceled[m],expired[m],outstanding,
                       int(idx('cancel_reason')[m]),int(idx('mask')[m]),idx('raw_backing_usd')[j],
                       *[idx(z)[m] for z in ['posted_room','clip_room','oi_room','band_room','share_room']]])
            worst=max(worst,rounding)
            nav=state[-1,0]+state[-1,1]
            principal=abs((nav-(op[0]+op[1]))-math.fsum(st.sum(axis=0)))
            verify(principal<=1e-6,'stream sums')
            f.write(json.dumps(dict(arm=arm,case=name,kind=e['kind'],ticket_count=int(eligible.sum()),
                attempts=int((tried>0).sum()),fills=len(trades),ordinary_conversion_over_clip=rounding,
                stream_total_residual=principal,corrected_proceeds=float(idx('corrected_proceeds_usd').sum())),
                sort_keys=True)+'\n')
            if serial%500==0:
                print(now(),serial,flush=True)
    dump(out/'check.json',dict(rows=serial,largest_inherited_clip_residue=worst,checks=digest(out/'protocol.jsonl'),
         tickets=digest(out/'tickets.csv')))
    print(now(),'complete',serial,worst,flush=True)

if __name__=='__main__':
    run(*(Path(p).resolve() for p in sys.argv[1:]))

