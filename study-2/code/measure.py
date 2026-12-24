"""Read the deterministic case record. No trade selection or engine run here."""
from pathlib import Path
import os,sys,csv,json,math,itertools,collections
from build import configure,digest,dump,verify,now,HERE
from criteria import gates

def scalar(x):
    if hasattr(x,'item'):
        return x.item()
    raise TypeError(type(x))

def usd(a):
    return float(np.sum(a,dtype=np.float64))

def count(a):
    return int(np.count_nonzero(a))

def maximum(a):
    return float(max(a)) if len(a) else None

def mean(a):
    return float(a.mean()) if len(a) else None

def row(d):
    return json.dumps(d,sort_keys=True,default=scalar,allow_nan=False)+'\n'

def loss(s,marks):
    pe,pb,fe,fb=marks[:4]
    return s[6]+(abs(s[2]*pe-s[4]*fe)+abs(s[3]*pb-s[5]*fb))+.5*(s[4]*fe+s[5]*fb)

def attribution(f,pre,pp,ov,beg,end,tr,st):
    old=np.vstack((pre,f[:-1]))
    prices=pp[:end,:4]*ov[:end,[0,1,0,1]]
    delta=prices[beg:]-prices[max(beg-1,0):end-1] if beg else np.diff(prices,axis=0,prepend=prices[0:1])
    q=ov[beg:end,5]
    grown=old[:,2]*(1.+pp[beg:end,6]*ov[beg:end,6])
    if not beg:
        grown[0]=old[0,2]
    gap=grown-old[:,4]
    reward=tr[:,P.SIGNED_W_BEFORE]
    parts=dict(staking_gap=reward*delta[:,0],principal_gap_eth=(gap-reward)*delta[:,0],
               principal_gap_btc=(old[:,3]-old[:,5])*delta[:,1],
               basis_eth=old[:,4]*(delta[:,0]-delta[:,2]),basis_btc=old[:,5]*(delta[:,1]-delta[:,3]),
               translation_eth=(1.-q)*old[:,4]*delta[:,2],translation_btc=(1.-q)*old[:,5]*delta[:,3])
    err=np.max(np.abs(sum(parts.values())-(st[:,1]+st[:,2])))
    verify(err<=1e-8,('price attribution',err))
    return gap,parts,err

def events(tr,f,nav,st,beg,rev,parent):
    """Labels are absolute. Read only the parent prefix through the clone anchor."""
    halt=np.flatnonzero(tr[:,P.HALT])
    if not halt.size:
        return []
    charges=-st[:,5:9].sum(axis=1)
    rearm=tr[:,P.REARM]
    if beg:
        verify(len(parent['nav'])>=beg,'missing parent prefix')
        nav=np.r_[parent['nav'][:beg],nav]
        charges=np.r_[parent['charges'][:beg],charges]
        rev=np.r_[parent['reversals'][:beg],rev]
        rearm=np.r_[parent['rearm'][:beg],rearm]
    resets=np.flatnonzero(rearm)
    record=[]
    for local in halt:
        t=beg+int(local)
        prior=resets[resets<=t]
        start=int(prior[-1]) if prior.size else 0
        verify(start<t,'no recorded close before halt')
        peak=start+int(np.argmax(nav[start:t]))
        item=dict(label=t,decision_high=f[local,8],decision=tr[local,P.DECISION],
                  peak_label=peak,recorded_peak=nav[peak],
                  costs_through_halt=usd(charges[peak+1:t+1]),
                  reversals_between=count(rev[peak+1:t]),rearm_search_start=start)
        if beg:
            item.update(anchor_to_halt_cost_usd=usd(charges[beg:t+1]),
                        inherited_peak_to_anchor_cost_usd=usd(charges[peak+1:beg]))
        record.append(item)
    return record

def stress_windows(nav,opening):
    peak=np.maximum.accumulate(nav)
    return dict(drawdown_post_anchor_closes=maximum(1.-nav/peak),
                drawdown_including_anchor=maximum(1.-nav/np.maximum(opening,peak)))

def orders(tape,tr,ov,beg,end,panel):
    results={}
    for j,name in enumerate(['ordinary','C4','C5_paired','C5_spot','halt','liquidation','cover','hedge'],1):
        v=tape[tape[:,1]==j]
        if len(v):
            q=ov[v[:,0].astype(int),5]
            results[name]=dict(events=len(v),spot_turnover=usd(v[:,5]),perp_turnover=usd(v[:,6]),
                         spot_cost=usd(v[:,7]),perp_fee=usd(v[:,8]*q),slip=usd(v[:,9]*q),
                         below_10=count((v[:,6]>0)&(v[:,6]<10.)),
                         off_grid_eth=count((v[:,2]==0)&(v[:,4]!=np.rint(v[:,4]*1e4)/1e4)))
    limits={}
    for a in (0,1):
        cap=.01*panel[beg:end,8+a]
        orig=tr[:,P.RAW_E+a]
        gross=tr[:,P.BUY_E+a]+tr[:,P.SELL_E+a]
        volume=np.zeros(len(tr))
        if a==0:
            volume=tr[:,P.FILLED]*panel[beg:end,2]*ov[beg:end,0]
        before=tr[:,P.BEFORE_ORDINARY_E+a]
        lims=[orig>cap,tr[:,P.ORDINARY_CLIP_E+a]>0,tr[:,P.ORDINARY_ROOM_E+a]>0,tr[:,P.ORDINARY_CASH_E+a]>0]
        verify((gross+volume<=1e5+1e-8).all(),'gross ordinary clip')
        limits['ETH' if a==0 else 'BTC']=dict(oi=count(lims[0]),clip=count(lims[1]),funding=count(lims[2]),
                   cash=count(lims[3]),multiple=count(sum(x.astype(int) for x in lims)>1),
                   oi_ties=count((orig>0)&(orig==cap)),clip_ties=count(abs(before)==1e5),
                   funded_ties=count((before>0)&(tr[:,P.ROOM_E+a]==tr[:,P.EXECUTION_D_USD_E+a])),
                   ordinary_unfilled_usd=usd(np.maximum(0.,abs(before)-gross)),max_executed=maximum(gross+volume))
    return results,limits


def describe(entry,rec,pp,ov,parent):
    beg,end=entry['beg'],entry['end']
    arm,kind,meta=entry['arm'],entry['kind'],entry['meta']
    f,i,st,tr,tape,pre,p=(rec[k] for k in ('f','i','streams','trace','fills','open_f','params'))
    z=ov[beg:end]
    marks=pp[beg:end,:4]*z[:,[0,1,0,1]]
    pe,pb,fe,fb=marks.T
    q=z[:,5]
    nav=f[:,0]+f[:,1]
    op=pre[0]+pre[1]
    verify(len(nav)==end-beg and nav[-1]==entry['final_nav'] and
           np.max(abs(nav-rec['rv']))<=1e-8 and np.max(abs(rec['ledger']-rec['rv']))<=1e-8,'stored balances')
    verify(min(nav)>0,'insolvent case requires adverse reporting')
    active=(f[:,4]*fe+f[:,5]*fb)>0.
    x=f[:,4]*fe+f[:,5]*fb
    matched=(np.minimum(f[:,2]-tr[:,0],f[:,4]-tr[:,1])*fe+np.minimum(f[:,3],f[:,5])*fb)/nav
    units=f[:,2]-f[:,4]
    signed=units*pe
    risk=abs(signed)/nav
    L=f[:,6]*q+(abs(f[:,2]*pe-f[:,4]*fe)+abs(f[:,3]*pb-f[:,5]*fb))+.5*x
    ex=L-.4*nav
    fresh=pp[beg:end,10]==0.
    pend=f[:,10:14].sum(axis=1)
    req=np.minimum((p[7]+p[8]*p[6]*(1.+p[7]))*x,p[11]*nav)
    peak=np.maximum.accumulate(nav)
    age=np.arange(len(nav))
    underwater=age-np.maximum.accumulate(np.where(nav>=peak,age,0))
    cuts=tr[:,P.C5_PAIR]>0
    buys=tr[:,P.BUY_E:P.BUY_B+1]
    sold=tr[:,P.CUT_E:P.CUT_B+1]
    buy=buys.sum(axis=1)>0
    rev=buy&cuts
    overlap=np.minimum(buys,sold)
    refused=tr[:,P.REFUSED_E:P.REFUSED_B+1].sum(axis=1)
    partial=refused>0
    corrections=tr[:,P.COVER]>0
    gap,parts,err=attribution(f,pre,pp,ov,beg,end,tr,st)
    breakdown,limits=orders(tape,tr,ov,beg,end,pp)
    ix=lambda c:(np.flatnonzero(c)+beg).tolist()
    summary=dict(case=entry['case'],arm=arm,kind=kind,family=meta['family'],opening=op,end_nav=nav[-1],
        cumulative=nav[-1]/op-1,growth=(nav[-1]/op)**(8760./len(nav))-1 if not beg else None,
        labels=len(nav),active=count(active),flat=count(~active&(f[:,2]+f[:,3]==0)),
        spot_only=count(~active&(f[:,2]+f[:,3]>0)),risk=mean(risk),active_risk=mean(risk[active]),
        max_risk=maximum(risk),signed_units=mean(units),signed_usd=mean(signed),
        mean_abs_units=mean(abs(units)),mean_abs_usd=mean(abs(signed)),max_abs_usd=maximum(abs(signed)),
        pretrade_signed_units=mean(gap),pretrade_abs_units=mean(abs(gap)),deployment=mean(x/nav),
        matched=mean(matched),capped_deployment=mean(np.minimum(1.5,x/np.maximum(.45*nav,1.))),
        drawdown=maximum(1.-nav/peak),hours_underwater=count(underwater),longest_underwater=int(underwater.max()),
        fresh_excess=maximum(ex[fresh]),stale_excess=maximum(ex[~fresh]),fresh_breaches=count(fresh&(ex>.01)),
        stale_breaches=count(~fresh&(ex>.01)),max_stale_deficit=maximum(tr[:,P.STALE_DEFICIT]),
        stale=count(~fresh),carried=count(tr[:,P.CARRY]),posted_mean=mean(f[:,6]),pending_max=maximum(pend),
        pending_mean=mean(pend),maintenance_deficit=maximum(np.maximum(.02*x-f[:,6],0.)),
        requirement_deficit=maximum(np.maximum(req-f[:,6],0.)),posted_below_requirement=count(f[:,6]<req),
        topups=count(tr[:,3]),requested=usd(tr[:,3]),withdrawn=usd(tr[:,4]),immediate=usd(tr[:,5]),
        overflows=count(tr[:,6]),overflow_refund=usd(tr[:,6]),credit=usd(tr[:,7:11]),refund=usd(tr[:,11:15]),
        failures=int(usd(tr[:,15])),retry_hours=count((tr[:,15]>0)&(tr[:,3]>0)),
        C4=count(tr[:,P.C4]),C5=count(cuts),C5_spot=count(tr[:,P.C5_SPOT]),
        C4_then_buy=count(buy&(tr[:,P.C4]>0)),buys=count(buy),reversals=count(rev),
        overlap_eth=usd(overlap[:,0]),overlap_btc=usd(overlap[:,1]),
        cross_asset=count(((buys[:,0]>0)&(sold[:,1]>0))|((buys[:,1]>0)&(sold[:,0]>0))),
        cross_only=count(rev&(overlap.sum(axis=1)==0)),screened_hours=count(partial),
        screened_reversal_labels=ix(rev) if arm in 'CD' else [],screened_out_usd=usd(refused),
        screen_topups=count(partial&(tr[:,3]>0)),screen_posted=usd(tr[partial,5]),screen_gas=-usd(st[partial,8]),
        halts=count(tr[:,P.HALT]),rearms=ix(tr[:,P.REARM]),halt_labels=ix(tr[:,P.HALT]),
        halt_intervals=events(tr,f,nav,st,beg,rev,parent),time_out=count(i[:,0]),
        liquidations=ix(tr[:,P.LIQ]),days_skipped=count(tr[:,P.MISSED]),signals=count(tr[:,P.SIGNAL]),
        attempted=count(tr[:,P.ATTEMPTED]),expired=count(tr[:,P.EXPIRED]),fills=count(tr[:,P.FILLED]),
        ticket_rejected=count((tr[:,P.ATTEMPTED]>0)&(tr[:,P.FILLED]==0)),cancelled_eth=usd(tr[:,P.CANCELLED]),
        requested_eth=usd(tr[:,P.SIGNAL]),executed_eth=usd(tr[:,P.FILLED]),
        positive_principal_gap=count(tr[:,P.RAW_BACKING_USD]>0),material_principal_gap=count(tr[:,P.RAW_BACKING_USD]>1e-8),
        forced_covers=count(corrections),cover_cost=usd(tr[:,P.COVERED_COST]),
        forced_dust=count(tr[:,P.DUST_COVER]),forced_off_grid=count(tr[:,P.OFFGRID]),
        corrected_proceeds=usd(tr[:,P.CORRECTED_PROCEEDS_USD]),equity_cost=-usd(st[:,5:9]),
        gross_turnover=usd(tape[:,5:7]),turnover_per_start=usd(tape[:,5:7])/op,
        price_split={k:usd(v) for k,v in parts.items()},attribution_error=err,
        streams=dict(zip(C.STREAM_NAMES,[usd(a) for a in st.T])),by_purpose=breakdown,capacity=limits,
        final_units=f[-1,2:6].tolist(),final_posted=f[-1,6],final_reserve=f[-1,7],final_pending=pend[-1],
        final_w_h_ticket=tr[-1,:3].tolist(),fresh_safe=not np.any(fresh&(ex>.01)),coverage=True)
    if kind=='history':
        summary.update(split=nav[28382],extension=nav[-1]/nav[28382]-1,
          extension_price={k:usd(v[28383:]) for k,v in parts.items()},
          end_eth_gap=units[-1],split_eth_gap=units[28382],
          ticket_masks=dict(collections.Counter(map(str,tr[tr[:,P.ATTEMPTED]>0,P.MASK].astype(int)))),
          carry_fills=count((tr[:,P.FILLED]>0)&(tr[:,P.CARRY]>0)),extension_fills=count(tr[28383:,P.FILLED]),
          opening_ticket=rec['open_extra'][2])
    elif kind=='path':
        join=(age>0)&(age%168==0)
        summary.update(reserve=meta['reserve'],edge=summary['growth']-meta['reserve'],
                       joins=count(join),at_join_reversals=count(rev&join),at_join_halts=count((tr[:,P.HALT]>0)&join),
                       join_move=usd(abs(st[join,1]+st[join,2])),all_move=usd(abs(st[:,1]+st[:,2])))
    if beg:
        h=beg-1
        base=parent['nav']
        verify(base[h]==op,'parent anchor NAV')
        summary.update(stress_windows(nav,op))
        lb=loss(pre,pp[h])
        anchor=lb/op
        family=meta['family']
        event=meta['event_hours'] or len(nav)
        trough=(np.min(nav)-op)/op
        verify(len(nav)==meta['hours_required'] and meta['anchor_used']==h,'stress horizon')
        usdc=(pre[6]+pre[7]+pre[10]+pre[11]+pre[12]+pre[13])/op
        amp=float(np.max(base[beg:end]-nav))/op-meta['depeg']*usdc if meta['depeg'] else None
        checks=dict(anchor=lb<=.40*op+.01,live=summary['fresh_safe'],
                    liquidations=family not in ('F1','F2','F3') or not summary['liquidations'],
                    f4=family!='F4' or (-trough<=anchor+1e-9 and -summary['cumulative']<=anchor+1e-9),
                    f5=amp is None or amp<=.01+1e-12)
        summary.update(anchor_bound=anchor,anchor_inactive=pre[4]+pre[5]<=0,anchor_ticket=rec['open_extra'][2],
            event_gain=(nav[event-1]-op)/op,trough=trough,amplification=amp,
            recovery_usd=usd(st[st[:,9]>0,9]),failures_requested=meta['failures_requested'],
            stress_gates=checks,stress_ok=all(checks.values()),coverage=summary['failures']==meta['failures_requested'],
            anchor=h,asset=meta['asset'],route=meta['latency'],shifted=meta['shifted'],duplicate=meta['duplicate'],
            selection_missing=meta['unavailable'])
    return summary,nav,active,risk


def stream_inputs(work,setup,hist):
    panel,se,sb,index=setup
    for name,pp,ov,p,beg,end,s,i,meta in sorted(cases.cases(*setup),key=lambda a:a[0]!='base_2000000'):
        if meta['family']=='fixture':
            continue
        for arm in 'ABCD':
            yield arm,name,pp,ov,meta
    for selector in 'ABCD':
        h=hist[selector]
        for name,ov,p,beg,end,meta in cases.scenarios(panel,index,h['f'],h['i']):
            for arm in ('ABCD' if selector=='A' else selector):
                yield arm,name,panel,ov,meta
    ov=RUN.identity_overlay(len(panel))
    for name,pp,idx,annual in cases.paths(panel,work/'results'):
        for arm in 'ABCD':
            yield arm,name,pp,ov,dict(family='F7',reserve=annual)

def line_when_ready(src,work):
    import time
    pos=src.tell()
    for _ in range(1800):
        line=src.readline()
        if line.endswith('\n'):
            return json.loads(line)
        src.seek(pos)
        if 'success' in json.loads((work/'execution.json').read_text()):
            line=src.readline()
            if not line:
                break
            return json.loads(line)
        time.sleep(1)
    raise ValueError('incomplete case log')

def analyze(work,dest):
    global np,P,cases,RUN,C
    verify(sys.flags.isolated and sys.dont_write_bytecode,'isolated reader')
    dest.mkdir(exist_ok=False)
    configure(dest)
    sys.path[:0]=[str(work/'updated/study'),str(HERE)]
    import numpy as np,policy as P,cases
    from engine import runner as RUN,constants as C
    setup=RUN.load_processed()
    hist={}
    folder=work/'evidence'
    out=dest/'tables'
    out.mkdir()
    main={}
    with (folder/'cases.jsonl').open() as src,(out/'measurements.jsonl').open('x') as sink:
        for j,(arm,name,pp,ov,meta) in enumerate(stream_inputs(work,setup,hist)):
            e=line_when_ready(src,work)
            verify((e['arm'],e['case'])==(arm,name) and e['status']==0 and
                   all(e['meta'][k]==v for k,v in meta.items()),(j,name,'metainfo'))
            path=folder/'cases'/e['file']
            verify(digest(path)==e['payload'],name)
            with np.load(path,allow_pickle=False) as arr:
                rec={k:arr[k] for k in arr.files}
            result,n,active,risk=describe(e,rec,pp,ov,hist.get(arm))
            if e['meta']['family'] in ('F1','F8'):
                import hashlib
                result['market_overlay_sha256']=hashlib.sha256(
                    ov[e['beg']:e['end'],:2].tobytes()).hexdigest()
            if e['kind']=='history':
                trace=rec['trace']
                buys=trace[:,P.BUY_E:P.BUY_B+1].sum(axis=1)>0
                hist[arm]=dict(f=rec['f'],i=rec['i'],nav=n,active=active,risk=risk,
                               rearm=trace[:,P.REARM],charges=-rec['streams'][:,5:9].sum(axis=1),
                               reversals=buys&(trace[:,P.C5_PAIR]>0))
                main[arm]=result
                if arm=='D':
                    common=hist['A']['active']&hist['B']['active']
                    all_common=np.logical_and.reduce([h['active'] for h in hist.values()])
                    dump(out/'joint.json',dict(AB=count(common),ABCD=count(all_common),
                          means_AB={a:mean(hist[a]['risk'][common]) for a in 'AB'},
                          means_ABCD={a:mean(hist[a]['risk'][all_common]) for a in 'ABCD'}))
                    dump(out/'historical.json',main)
            sink.write(row(result))
            if j%100==99 or j==31:
                print(now(),j+1,arm,name,flush=True)
                sink.flush()
        verify(not src.readline(),'more cases than expected')
    print(now(),'measured',j+1,flush=True)
if __name__=='__main__':
    analyze(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())

