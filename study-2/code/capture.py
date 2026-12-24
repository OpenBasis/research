"""Run the predeclared grid, persist replayable case evidence, never select by performance."""
import csv, json, os, zipfile, io, hashlib, collections
from pathlib import Path
import numpy as np
from engine import runner as RUN, rules as RL
import cases, policy as P, historical
from experiment import simulate, clone, reconcile, sha, save_failure
from build import now,dump,digest,verify,HERE

def persist(path,r):
    # Use lossless column-major compression. t in a fill is an absolute label.
    # Row zero in matrices is the first simulated hour, row -1 the final close.
    fields=dict(open_f=r.initial[0],open_i=r.initial[1],open_extra=r.initial[2],
                f=r.f[r.sl],i=r.i[r.sl],streams=r.s[r.sl],trace=r.tr[r.sl],fills=r.fills,
                rv=r.rv,ledger=r.ledger,params=r.p)
    with zipfile.ZipFile(path,'x') as z:
        for name,a in fields.items():
            buf=io.BytesIO()
            np.save(buf,np.asfortranarray(a),allow_pickle=False)
            zi=zipfile.ZipInfo(name+'.npy',(1980,1,1,0,0,0))
            z.writestr(zi,buf.getbuffer(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=1)

def validate(r):
    verify(r.status==0 and np.all(r.tr[r.sl,P.COMPLETE]==1),'status or horizon')
    bad=reconcile(r)
    verify(not bad,('accounting',bad))
    tr=r.tr[r.sl]
    verify(not tr[:,P.POST_CUT].any(),'post-fill reduction')
    verify(np.isfinite(tr).all() and all(np.isfinite(a).all() for a in r.arrays),'nonfinite')
    verify(np.all(tr[:,P.GROSS_EXCESS_USD]-tr[:,P.CORRECTED_PROCEEDS_USD]<=1e-8),'unsupported proceeds')
    verify(np.max(abs(np.r_[r.initial[2][2],tr[:-1,2]]+tr[:,P.SIGNAL]-tr[:,P.CANCELLED]-
                      tr[:,P.EXPIRED]-tr[:,P.FILLED]-tr[:,2]))<=1e-12,'ticket reconciliation')
    ticks=np.arange(r.start,r.end)
    h=tr[:,P.FILLED]>0.
    a=tr[:,P.ATTEMPTED]>0.
    verify(not np.any((ticks[a]%24==0)|(r.panel[r.sl,10][a]>0)) and
           len(np.unique(ticks[a]//24))==a.sum(),'attempt timing')
    if h.any():
        x=tr[h,P.FILLED]*r.panel[r.sl,2][h]*r.ov[r.sl,0][h]
        verify((x>=10.).all() and (tr[h,P.FILLED]==np.rint(tr[h,P.FILLED]*1e4)/1e4).all()
               and (tr[h,P.C4:P.C5_SPOT+1]==0).all() and (tr[h,P.SELL_E]==0).all()
               and (tr[h,P.FILLED]<=tr[h,P.STORED_Q]).all() and (tr[h,P.FILLED]<=tr[h,P.AVAILABLE_Q]).all(),
               'ticket size or priority')
    return r

def capture(work,out,setup):
    panel,se,sb,index=setup
    dest=out/'cases'
    dest.mkdir()
    identity={r['case']:r for r in map(json.loads,(out/'identity.jsonl').read_text().splitlines())}
    verify(len(identity)==1681,'missing identity check')
    history={}
    log=(out/'cases.jsonl').open('x')
    clock=(work/'chronology.jsonl').open('x')
    serial=0
    def stamp(what):
        print(json.dumps(dict(utc=now(),event=what)),file=clock,flush=True)
        print(now(),what,flush=True)
    def one(name,arm,kind,pp,ov,p,beg,end,ini,meta,curves=(se,sb)):
        nonlocal serial
        r=simulate(arm,pp,ov,p,curves,beg,end,ini)
        if kind=='history':
            stamp(f'first history {arm} {name} closing NAV {r.final[0][0]+r.final[0][1]!r}')
        try:
            validate(r)
            traj=sha(*r.arrays)
            if arm=='A' and kind!='own':
                verify(traj==identity[name]['sha256'] and sha(r.tr[r.sl],r.fills)==identity[name]['trace'],
                       'instrumentation or baseline drift '+name)
            if kind=='history':
                history[arm]=r
                nav=r.f[:,0]+r.f[:,1]
                historical.historical(out,work/'updated',work/'results',arm,nav,r.tr[:,P.REQUEST],
                         r.tr[:,P.WITHDRAWAL],r.f[:,4]*pp[:,2]+r.f[:,5]*pp[:,3],r.s)
                # Identical prefix on the actual dates, without any future labels.
                for stop in (25,169,28383):
                    prefix=simulate(arm,pp[:stop],ov[:stop],p,curves)
                    verify(sha(prefix.f,prefix.i,prefix.s,prefix.tr,prefix.fills)==
                           sha(r.f[:stop],r.i[:stop],r.s[:stop],r.tr[:stop],r.fills[r.fills[:,0]<stop]),
                           'actual prefix '+str(stop))
            leaf=f'{serial:05d}_{arm}.npz'
            persist(dest/leaf,r)
            serial+=1
            info=dict(case=name,arm=arm,kind=kind,meta=meta,beg=beg,end=end,file=leaf,sha256=traj,
                      status=r.status,errors=r.errors,trace=sha(r.tr[r.sl],r.fills),
                      final_nav=float(r.final[0][0]+r.final[0][1]),payload=digest(dest/leaf))
            log.write(json.dumps(info,sort_keys=True,allow_nan=False,default=lambda x:x.item())+'\n')
            if serial<=32 or serial%100==0:
                log.flush()
                stamp(f'{serial} {kind} {arm} {name}')
        except BaseException:
            save_failure(work,name,r)
            raise
    rows=list(cases.cases(*setup))
    rows.sort(key=lambda x:x[0]!='base_2000000')
    for name,pp,ov,p,beg,end,a,b,meta in rows:
        if meta['family']=='fixture':
            continue
        kind='history' if name=='base_2000000' else 'sensitivity'
        for arm in 'ABCD':
            one(name,arm,kind,pp,ov,p,beg,end,None,meta)
    for selector in 'ABCD':
        driver=history[selector]
        kind='paired' if selector=='A' else 'own'
        count=0
        for name,ov,p,beg,end,meta in cases.scenarios(panel,index,driver.f,driver.i):
            count+=1
            for arm in ('ABCD' if selector=='A' else selector):
                one(name,arm,kind,panel,ov,p,beg,end,clone(history[arm],beg-1),meta)
        if selector=='A':
            verify(count==672,'paired rows')
        stamp(f'{kind} {selector} selector rows {count}')
    p=RL.params_vector(RL.load_rules(),2e6)
    ov=RUN.identity_overlay(len(panel))
    for name,pp,idx,annual in cases.paths(panel,work/'results'):
        meta=dict(family='F7',index=sha(idx),reserve=annual)
        for arm in 'ABCD':
            one(name,arm,'path',pp,ov,p,0,len(panel),None,meta)
    stamp(f'complete {serial}')
    log.close()
    clock.close()
