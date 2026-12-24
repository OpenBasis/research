"""Invented observations. No market panel is used for the order tests."""
import numpy as np
from engine import runner as RUN,rules as RL
from experiment import simulate,clone,sha,reconcile
from criteria import growth,gates
from build import dump
import policy as P

def suite(out):
    checks=[]
    def ok(label,condition):
        if not condition:
            raise AssertionError(label)
        checks.append(label)
        print('fixture',label,flush=True)
    rules=RL.load_rules()
    p=RL.params_vector(rules,10000.)
    rate=p[7]+p[8]*p[6]*(1.+p[7])
    zero=np.zeros((1,6))
    curves=(zero,zero)
    def data(n):
        pp=np.zeros((n,13))
        pp[:,:4]=200.
        pp[:,8:10]=1e9
        return pp,RUN.identity_overlay(n)
    def state(w=.1,h=0.,ticket=0.,posted=1500.,nav=10000.,k=10.5):
        s,i=RUN.fresh_state(nav)
        s[2:6]=[k+w,k,k+h,k]
        s[6]=posted
        s[7]=nav-posted-(2*k+w)*200.
        return s,i,np.array([w,h,ticket])
    def run(arm,pp,ov,ini=None,start=0,end=None,params=p):
        r=simulate(arm,pp,ov,params,curves,start,end,ini)
        err=reconcile(r)
        if err or r.status!=0:
            raise AssertionError((arm,err,r.status))
        return r
    def attempt(room=1e6,oi=1e9,q=.1,w=.11,prior=0.,tab=zero):
        s,i,v=state(w,posted=(4200.+room)*(rate+p[23]) if room<100. else 1500.)
        s[10]=100.
        s[7]-=100.
        r=np.zeros(len(P.TRACE))
        r[:3]=w,0,q
        r[P.BUY_E]=prior
        tape=np.zeros((8,10))
        st=np.zeros(11)
        P.attempt(2,s,r,st,200.,200.,200.,200.,tab,0,p,1.,1.,oi,tape,np.zeros(1,dtype=np.int64))
        return r,st
    r,st=attempt(12.35)
    ok('posted only, $100 pending excluded',r[P.FILLED]==.0617 and abs(r[P.CANCELLED]-.0383)<1e-14)
    r,st=attempt(oi=211235.)
    ok('OI ceiled, no rounding up',r[P.FILLED]==.0617 and r[P.MASK]==8)
    ok('shared clip gross',attempt(prior=99987.65)[0][P.FILLED]==.0617)
    ok('below $10 rejected',attempt(q=.04999)[0][P.FILLED]==0.)
    ok('$10 accepted',attempt(q=.05)[0][P.FILLED]==.05)
    ok('inventory limits positive units',attempt(w=.0483)[0][P.FILLED]==0.)
    tab=np.array([[0.,.001,.002,.003,.004,.005]])
    r,st=attempt(q=.05,prior=990.,tab=tab)
    ok('incremental same-direction impact',abs(st[7]+(1.-.99*.99))<1e-13 and st[6]==0.)
    for d in [np.nextafter(1e-8,0.),1e-8,np.nextafter(1e-8,np.inf)]:
        s,i,v=state()
        r=np.zeros(len(P.TRACE))
        r[P.RAW_BACKING_USD]=d
        r[P.W]=.1
        P.signal(0,s,i,r,False,False)
        ok('principal classification '+repr(float(d)),bool(r[2])==(d<=1e-8))
    pp,ov=data(27)
    pp[1,10]=1.
    pp[2,6]=.01/10.6
    pp[2,8]=211235.
    x=run('B',pp,ov,state())
    ok('defer, clip, cancel, no retry',abs(x.tr[0,2]-.1)<1e-12 and x.tr[1,2]==x.tr[0,2] and
       x.tr[2,P.FILLED]==.0617 and abs(x.tr[2,0]-x.tr[2,1]-.0483)<1e-12 and
       not np.any(x.tr[3:24,P.ATTEMPTED]))
    pp[1:24,10]=1.
    pp[2,6]=0.
    y=run('B',pp,ov,state())
    z=run('B',pp,ov,clone(y,0),1)
    ok('expiry and clone preserve time',y.tr[24,P.EXPIRED]>0 and y.tr[24,2]==y.tr[0,2] and
       sha(y.tr[1:],y.f[1:],y.s[1:])==sha(z.tr[1:],z.f[1:],z.s[1:]))
    ov[1:3,3]=1.
    ov[3,4]=.5
    z=run('B',pp,ov,clone(y,0),1)
    ok('death cancels, recovery is cash',z.tr[1,P.CANCEL_REASON]==1. and z.f[1,4]==0 and z.s[3,9]>0 and z.tr[3,1]==0)
    pp,ov=data(4)
    pp[0,10]=1.
    ok('missed cutoff',run('B',pp,ov,state()).tr[0,P.MISSED]==1.)
    pp[0,10]=0.
    pp[1,8]=200000.
    r=run('B',pp,ov,state())
    ok('partial ordinary unwind cancels',r.tr[1,P.SELL_E]>0 and r.tr[1,P.CANCELLED]>0 and r.tr[1,P.FILLED]==0)
    pp[1,8]=1e9
    pp[1,10]=1.
    pp[1,6]=-.03/10.58
    r=run('B',pp,ov,state(.08,.07))
    ok('negative yield, stale then forced dust cover',r.tr[1,P.STALE_DEFICIT]>0 and abs(r.tr[2,P.COVER]-.02)<1e-12
       and r.tr[2,P.DUST_COVER]==1. and r.tr[2,P.COVERED_COST]>0 and r.s[2,6]==0)
    pp,ov=data(3)
    s,i,v=state(.2,.1,k=10.)
    s[3]=s[5]=2.
    s[7]+=1600.
    s[8]=12000.
    s[10]=123.
    s[7]-=123.
    i[4]=2
    z=run('B',pp,ov,(s,i,v))
    ok('halt closes once, pending survives and lands',z.tr[0,P.HALT]==1. and z.f[0,10]==123. and
       z.f[2,10]==0. and np.all(z.f[0,2:6]==0.) and z.fills[:,3].sum()==-12.2 and z.fills[:,4].sum()==-12.1)
    a,b,c=state(.2,.1,k=10.)
    rec=np.zeros(len(P.TRACE))
    rec[:3]=c
    P.paired(a,np.zeros(11),1.,200.,200.,200.,200.,zero,zero,0,p,1.,1.,rec,True,1,
             np.zeros((2,10)),np.zeros(1,dtype=np.int64),3)
    ok('paired close leaves excess rewards',abs(a[2]-.1)<1e-12 and abs(rec[0]-.1)<1e-12 and rec[1]==0.)
    a[2]=.99
    a[4]=1.
    a[7]=0.
    rec[:]=0.
    P.paired(a,np.zeros(11),1.,100.,100.,100.,100.,zero,zero,0,p,1.,1.,rec,True,1,
             np.zeros((2,10)),np.zeros(1,dtype=np.int64),3)
    ok('overhedged sale only credits .99',a[7]==99.-99.*p[17] and rec[P.CORRECTED_PROCEEDS_USD]>0)
    for posted in [84.,np.nextafter(84.,0.)]:
        ini=state(0.,posted=posted)
        z=run('A',pp,ov,ini,end=1)
        ok('strict maintenance '+str(posted),z.i[0,8]==int(posted<84.) and z.i[0,11]==0)
    for n in [9200.,9200.01]:
        ini=state(nav=n)
        ini[0][8]=10000.
        z=run('A',pp,ov,ini,end=1)
        ok('8% halt '+str(n),z.i[0,0]==int(n<=9200.))
    pp,ov=data(170)
    pp[1,10]=1.
    ini=state()
    ini[1][0]=1
    z=run('A',pp,ov,ini)
    ok('167 and 168 eligible re-arm',z.i[167,0]==1 and z.i[168,0]==0 and z.tr[168,P.REARM]==1.)
    pp,ov=data(3)
    ini=state()
    ini[0][10:12]=25.
    ini[0][7]-=50.
    ini[1][4:6]=1
    ov[1,8]=2
    z=run('A',pp,ov,ini)
    ok('two failed landings',z.i[1,13]==2 and z.tr[1,11:13].sum()==50.)
    ini=state(k=0.,w=0.,posted=0.)
    ini[0][10:]=1.
    ini[0][7]-=4.
    ini[1][4:8]=8
    ov[0,2]=8
    z=run('A',pp,ov,ini,end=1)
    ok('queue overflow refund plus gas',z.tr[0,3]==z.tr[0,6]>0. and z.s[0,8]==-1.5)
    ov[0,2]=-1.
    ov[1,8]=0.
    for room in [.99,1.,1.01]:
        q=p.copy()
        q[5]=room
        z=run('A',pp,ov,end=1,params=q)
        ok('ordinary floor '+str(room),(z.f[0,4]>0)==(room>=1.))
    for e in [.95*4200.*rate-.1,.95*4200.*rate+.1]:
        ini=state(0.,posted=e)
        ini[0][7]=0.
        ini[0][8]=ini[0][0]=4200.+e
        par=p.copy()
        par[11]=.5
        z=run('A',pp,ov,ini,end=1,params=par)
        ok('C4 funding threshold '+str(e),(z.tr[0,P.C4]>0)==(e<.95*4200.*rate))
    for e in [1900.,1900.002]:
        s,i,v=state(0.,posted=e)
        r=np.zeros(len(P.TRACE))
        P.enforce(s,i,np.zeros(11),r,200.,200.,200.,200.,zero,zero,0,p,1.,1.,True,False,0,np.empty((30,10)),np.zeros(1,dtype=np.int64))
        ok('C5 tolerance '+str(e),bool(r[P.PASSES])==(e>1900.001))
    s,i,v=state(0.,posted=5000.)
    r=np.zeros(len(P.TRACE))
    P.enforce(s,i,np.zeros(11),r,200.,200.,200.,200.,zero,zero,0,p,1.,1.,True,False,0,np.empty((30,10)),np.zeros(1,dtype=np.int64))
    ok('infeasible C5 residual visible',P.book(s,200.,200.,200.,200.,1.)[2]>4000.)
    s,i,v=state(0.,posted=149.90,nav=1000.,k=1.25)
    before=s.copy()
    ok('C5 unsafe $1 trial omitted',P.screen_buy(s,0,.005,1.,1.,200.,200.,200.,200.,zero,0,p,1.,1.)[0]==0. and np.array_equal(s,before))
    pp[1,8]=np.nan
    try:
        simulate('B',pp,ov,p,curves)
    except ValueError as exc:
        ok('unknown capacity',str(exc)=='unknown open interest')
    else:
        raise AssertionError('unknown capacity')
    pp,ov=data(30504)
    pp[1:4,0:4]=210.
    pp[24,10]=1.
    ov[122:151,5]=.98
    for left,right in [('A','B'),('C','D')]:
        a=run(left,pp,ov)
        b=run(right,pp,ov)
        ok('zero accrual '+left+'='+right,sha(*a.arrays)==sha(*b.arrays))
        ok('both assets '+left,a.f[0,4]>0. and a.f[0,5]>0.)
    pp[:,6]=.000004
    for arm in 'ABCD':
        full=run(arm,pp,ov)
        for stop in [24,25,26,168,169,28383]:
            short=run(arm,pp[:stop].copy(),ov[:stop].copy())
            changed=pp.copy()
            changed[stop:,0]*=1.07
            alt=run(arm,changed,ov,end=stop)
            ok(arm+' prefix and future mutation '+str(stop),
               sha(full.f[:stop],full.i[:stop],full.s[:stop],full.tr[:stop])==
               sha(short.f,short.i,short.s,short.tr)==sha(alt.f,alt.i,alt.s,alt.tr))
        z=run(arm,pp,ov,clone(full,24),25,end=170)
        ok(arm+' cloned continuity',sha(z.f[25:],z.tr[25:])==sha(full.f[25:170],full.tr[25:170]))
    ok('growth equality',growth(.04,.04,2e6,2e6))
    ok('one cent',not growth(.04,.039999999,2e6,2e6-.01))
    ok('machine tie',not growth(.04,.04,2e6,np.nextafter(2e6,0.)))
    ex=dict(growth=.04,end_nav=2e6,risk=.01,active_risk=.01,deployment=.4,matched=.4,drawdown=.1)
    trial=dict(ex,risk=.001,active_risk=.001,deployment=.38,matched=.9499*.4)
    g=gates(ex,trial,.04,.03,.03,1,1,True)
    ok('strict reserve and independent retention',g['total'] and not g['matched'] and not g['reserve_history'] and not g['reserve_p5'] and g['exposure_all'])
    full.s[4,0]+=.01
    ok('tampered funding rejected','funding_stream_usd' in reconcile(full))
    full.s[4,0]-=.01
    full.fills[0,5]+=.01
    ok('tampered gross rejected','gross_spot_usd' in reconcile(full))
    # An artificial extreme execution charge makes each loss-limit pass shrink NAV.
    s,i,v=state(0.,posted=2100.)
    r=np.zeros(len(P.TRACE))
    par=p.copy()
    par[17]=.75
    P.enforce(s,i,np.zeros(11),r,200.,200.,200.,200.,zero,zero,0,par,1.,1.,True,False,0,np.empty((30,10)),np.zeros(1,dtype=np.int64))
    nav,_,loss=P.book(s,200.,200.,200.,200.,1.)
    ok('eight passes with remaining breach',r[P.PASSES]==8. and loss>.4*nav+.01)
    for move in [10.,-10.]:
        pp,ov=data(2)
        pp[0,:4]=100.
        pp[1,:4]=100.+move
        pp[1,6]=.01
        pp[1,10]=1.
        ini=state(0.,posted=1500.,k=10.)
        ini[0][7]=6500.
        z=run('A',pp,ov,ini,start=1)
        ok('accrue before mark '+str(move),abs(z.s[1,3]-10.)<1e-10 and abs(z.s[1,1]+z.s[1,2]-.1*move)<1e-10)
        pp[1,6]=0.
        ini[0][4]+=.1
        z=run('A',pp,ov,ini,start=1)
        ok('excess short signs '+str(move),abs(z.s[1,1]+z.s[1,2]+.1*move)<1e-10)
    # Unrestricted and partial screens, plus two sequential trial purchases.
    s,i,v=state(0.,posted=149.,nav=1000.,k=1.25)
    u,d,b=P.screen_buy(s,0,.1,20.,20.,200.,200.,200.,200.,zero,0,p,1.,1.)
    u2,d2,b2=P.screen_buy(b,1,.1,20.,20.,200.,200.,200.,200.,zero,0,p,1.,1.)
    ok('sequential screen partial then no BTC',1.<d<20. and d2==0. and np.array_equal(b,b2))
    s[6]-=15.
    s[7]+=15.
    ok('unrestricted screen',P.screen_buy(s,0,.1,20.,20.,200.,200.,200.,200.,zero,0,p,1.,1.)[0]==.1)
    pp,ov=data(3)
    pp[1,6]=-.03/10.58
    z=run('B',pp,ov,state(.08,.07,.01),start=1)
    ok('forced protection before voluntary',z.tr[1,P.COVER]>0. and z.tr[1,P.CANCEL_REASON]==4 and z.tr[1,P.FILLED]==0.)
    dump(out/'fixtures.json',checks)
    return checks
