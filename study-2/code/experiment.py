"""One path interface for baseline verification, synthetic checks and the sealed comparisons."""
from types import SimpleNamespace as Bag
from pathlib import Path
import csv, json, hashlib, shutil
import numpy as np
from engine import runner as RUN, rules as RL
import policy as P
import operated, cases, ledger
from build import verify, dump, now, digest

def sha(*arrays):
    h=hashlib.sha256()
    for a in arrays:
        h.update(memoryview(np.ascontiguousarray(a)).cast('B') if a.size else b'')
    return h.hexdigest()

def simulate(arm,panel,ov,params,curves,beg=0,end=None,initial=None,record=1):
    if end is None:
        end=len(panel)
    if initial is None:
        a,b=RUN.fresh_state(params[22])
        initial=(a,b,np.zeros(3))
        fresh=1
    else:
        fresh=0
    sf,si,v=(z.copy() for z in initial)
    if not (0<=beg<end<=len(panel) and len(ov)>=end and len(v)==3 and len(sf)==14 and len(si)==14):
        raise ValueError('invalid run range')
    f=np.zeros((end,14))
    i=np.zeros((end,14),dtype=np.int64)
    s=np.zeros((end,11))
    tr=np.zeros((end,len(P.TRACE)))
    tape=np.empty(((end-beg)*8+500,10))
    cursor=np.zeros(1,dtype=np.int64)
    status=operated.run_engine(panel,ov,*curves,params,sf,si,beg,end,fresh,s,f,i,record,
                               arm in 'BD',arm in 'CD',v,tr,tape,cursor)
    sl=slice(beg,end)
    fills=tape[:cursor[0]].copy()
    arrays=(f[sl],i[sl],s[sl],sf,si)
    return Bag(arm=arm,f=f,i=i,s=s,start=beg,end=end,tr=tr,fills=fills,initial=initial,
               p=params,panel=panel,ov=ov,curves=curves,final=(sf,si,v),status=status,
               sl=sl,arrays=arrays,fresh=fresh)

def reconcile(r):
    a,b,v=r.initial
    r.rv,r.ledger,r.errors=ledger.reconcile(r.panel,r.ov,*r.curves,r.p,r.start,r.end,a,b,
                                            r.f,r.i,r.s,r.tr,r.fills,v[:2])
    return {k:val for k,val in r.errors.items() if not np.isfinite(val) or val>(
        1e-6 if k=='principal_usd' else 0 if k.endswith('count') else 1e-8)}

def clone(r,h):
    return (r.f[h],r.i[h],r.tr[h,:3])

def save_failure(work,name,r,ref=None):
    path=work/'failure'
    path.mkdir(exist_ok=True)
    np.savez(path/'trace.npz',*r.arrays,r.tr[r.sl],r.fills,r.panel,r.ov,r.p,*r.initial)
    if ref is not None:
        np.savez(path/'untouched.npz',*ref)
    dump(path/'details.json',dict(case=name,arm=r.arm,errors=getattr(r,'errors',{}),status=r.status))

def proof(work,out,setup):
    panel,se,sb,index=setup
    with (work/'results/checks/updated/equality.csv').open() as f:
        eq={r['run']:r for r in csv.DictReader(f)}
    log=(out/'identity.jsonl').open('x')
    seen=set()
    worst={}
    def check(name,pp,ov,p,beg,end,ini,curves,light=False):
        r=simulate('A',pp,ov,p,curves,beg,end,ini)
        a,b,_=r.initial
        ref=RUN.run(pp,*curves,p,ovl=ov,state_f=a.copy(),state_i=b.copy(),t_start=beg,t_end=end,
                    fresh_init=r.fresh)
        raw=(ref.state_f[r.sl],ref.state_i[r.sl],ref.streams[r.sl],ref.final_f,ref.final_i)
        row=eq[name]
        try:
            expected=row['original_sha256']
            same=[np.array_equal(x.view(np.uint64),y.view(np.uint64)) for x,y in zip(raw,r.arrays)]
            actual=sha(*r.arrays)
            verify(name not in seen and all(same) and actual==expected and ref.status==r.status==0,
                   (name,actual,expected,same,ref.status,r.status))
            verify(int(row['t_start'])==beg and int(row['t_end_exclusive'])==end and
                   np.all(r.tr[r.sl,P.COMPLETE]==1),name+' horizon')
            if light:
                lite=simulate('A',pp,ov,p,curves,beg,end,ini,0)
                untouched=RUN.run(pp,*curves,p,record=0)
                verify(lite.status==untouched.status==0 and sha(*lite.arrays[2:])==sha(*raw[2:])==
                       sha(untouched.streams,untouched.final_f,untouched.final_i) and
                       sha(lite.tr,lite.fills)==sha(r.tr,r.fills), name+' record=0')
            bad=reconcile(r)
            verify(not bad,(name,bad))
            verify(np.max(r.tr[r.sl,P.GROSS_EXCESS_USD])<=1e-8,name+' unsupported sale')
        except BaseException:
            save_failure(work,name,r,raw)
            raise
        seen.add(name)
        for k,v in r.errors.items():
            worst[k]=max(v,worst.get(k,0.))
        log.write(json.dumps(dict(case=name,beg=beg,end=end,sha256=actual,registered=expected,exact=same,
                      status=r.status,record_zero=light,errors=r.errors,trace=sha(r.tr[r.sl],r.fills),
                      proceeds_excess=float(r.tr[r.sl,P.GROSS_EXCESS_USD].max())),sort_keys=True)+'\n')
        if len(seen)%100==0 or len(seen)<=9:
            log.flush()
            print(now(),'verified A',len(seen),name,flush=True)
        return r
    for name,pp,ov,p,beg,end,a,b,meta in cases.cases(*setup):
        ini=(a,b,np.zeros(3)) if a is not None else None
        curves=(np.zeros((1,6)),)*2 if meta['zero_slip'] else (se,sb)
        r=check(name,pp,ov,p,beg,end,ini,curves)
        if name=='base_2000000':
            base=r
            verify(np.array_equal(r.f[:,0]+r.f[:,1],np.load(work/'results/tables/nav_series_2m.npy')),'A NAV')
    anchors=set()
    for name,ov,p,beg,end,meta in cases.scenarios(panel,index,base.f,base.i):
        if meta['anchor_label']!='census_event':
            anchors.add(meta['anchor_requested'])
        check(name,panel,ov,p,beg,end,clone(base,beg-1),(se,sb))
    verify(len(seen)==681 and sorted(anchors)==list(cases.A_ANCHORS),'anchor coverage')
    p=RL.params_vector(RL.load_rules(),2e6)
    ov=RUN.identity_overlay(len(panel))
    for name,pp,idx,annual in cases.paths(panel,work/'results'):
        check(name,pp,ov,p,0,len(pp),None,(se,sb),True)
    log.close()
    verify(seen==set(eq) and len(seen)==1681,'register')
    dump(out/'A.json',dict(equal=len(seen),paths_both_modes=1000,history=sha(*base.arrays),stress=672,
         anchors=sorted(anchors),maximum=worst,identity_sha256=digest(out/'identity.jsonl')))
    print(now(),'A identity complete',worst,flush=True)

def execute(mode,work,out):
    setup=RUN.load_processed()
    panel,se,sb,index=setup
    verify(index['window_start_s']==1687478400 and index['window_end_s']==1797289200 and
           len(panel)==30504 and np.isfinite(panel).all() and np.isfinite(se).all() and np.isfinite(sb).all()
           and panel[:,11].min()>=0 and panel[:,11].max()<min(len(se),len(sb)),'clock and panel')
    for file in ['operated.py','operated.diff','input-identity.json']:
        shutil.copyfile(work/file,out/file)
    dump(out/'columns.json',dict(trace=P.TRACE,fills=P.FIELDS))
    if mode=='identity':
        proof(work,out,setup)
    elif mode=='candidate':
        from fixtures import suite
        from capture import capture
        proof(work,out,setup)
        verify(digest(out/'identity.jsonl')=='264f89f56c57b80a5e6161826fd95371d8c85a80c1d4e05829a8684515d63eb9','A receipt drift')
        suite(out)
        verify(digest(out/'fixtures.json')=='76ec201ad7342048a3b2a641523d02de4eda1d8eee09b6e55b6addf9e49079a4','fixtures drift')
        capture(work,out,setup)
    elif mode=='fixtures':
        from fixtures import suite
        suite(out)
    else:
        raise ValueError(mode)

