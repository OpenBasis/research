"""Private extensions to the pinned core. USD unless explicitly face or units."""
import numpy as np
from numba import njit
from engine import constants as C
from engine.core import _slip_frac

TRACE="""W H pending_ETH request withdrawal immediate overflow credit0 credit1 credit2 credit3
refund0 refund1 refund2 refund3 failures void_eth void_btc decision rearm
raw_backing_usd gross_excess_usd corrected_proceeds_usd C4 C5_pair C5_spot passes
buy_e buy_b sell_e sell_b cut_e cut_b spot_only halt liq cover dust_cover offgrid
expired cancelled cancel_reason signal missed attempted capped submitted filled rejected mask
stored_Q available_Q clip_room oi_room band_room share_room posted_room trial_failures
raw_e raw_b want_e want_b plan_e plan_b room_e room_b cash_e cash_b screen_e screen_b
refused_e refused_b stale_deficit raw_at_attempt sold_W actual_hedge_fee actual_hedge_slip
post_cut complete principal_before_actions spot_at_signal short_at_signal W_at_signal H_at_signal
covered_cost total_close carry stale_signal current_signal_id request_slot delay actual_exit
ordinary_clip_e ordinary_clip_b ordinary_room_e ordinary_room_b ordinary_cash_e ordinary_cash_b
before_ordinary_e before_ordinary_b execution_d_usd_e execution_d_usd_b signed_W_before
""".split()
assert len(TRACE)==len(set(TRACE))
globals().update({x.upper():j for j,x in enumerate(TRACE)})
FIELDS='hour purpose asset spot_units short_units gross_spot_usd gross_perp_usd spot_fee_usd perp_fee_face impact_face'.split()

@njit
def book(s,pe,pb,fe,fb,q):
    pending=s[10]+s[11]+s[12]+s[13]
    nav=s[2]*pe+s[3]*pb+(s[6]+s[7]+pending)*q
    x=s[4]*fe+s[5]*fb
    loss=s[6]*q+(abs(s[2]*pe-s[4]*fe)+abs(s[3]*pb-s[5]*fb))+0.5*x
    return nav,x,loss

@njit
def logfill(tape,cursor,t,why,a,u,k,gross,x,cost,fee,slip):
    if u==0. and k==0.:
        return
    j=cursor[0]
    if j>=len(tape):
        raise ValueError("fill buffer exhausted")
    row=tape[j]
    row[0],row[1],row[2],row[3],row[4]=t,why,a,u,k
    row[5],row[6],row[7],row[8],row[9]=gross,x,cost,fee,slip
    cursor[0]=j+1

@njit
def log_shorts(tape,cursor,t,why,s,fe,fb,te,tb,day,p,m):
    for a in range(2):
        k=s[4+a]
        f=fe if a==0 else fb
        x=k*f
        tab=te if a==0 else tb
        logfill(tape,cursor,t,why,a,0.,-k,0.,x,0.,p[16]*x*m,_slip_frac(tab,day,x)*k*f*m)

@njit
def cancel(r,reason):
    if r[PENDING_ETH]>0:
        r[CANCELLED]+=r[PENDING_ETH]
        r[PENDING_ETH]=0.
        r[CANCEL_REASON]=reason

@njit
def sale(s,r,a,k,spot,hedge,spot_only):
    """Allocate before mutating either leg. Return units credited by the cash posting."""
    u=s[2+a]
    actual=min(k,u)
    over=(k-actual)*spot
    r[GROSS_EXCESS_USD]+=over
    if hedge:
        r[CORRECTED_PROCEEDS_USD]+=over
    if a==0:
        w,h=r[W],r[H]
        principal=max(0.,u-w)
        reward_close=0. if spot_only else max(0.,k-(s[4]-h))
        reward_close=min(h,reward_close)
        ordinary=k-reward_close
        principal_used=min(principal,ordinary)
        reward_used=min(w,reward_close)
        rest=max(0.,actual-(principal_used+reward_used))
        reward_used+=min(w-reward_used,max(0.,rest-(principal-principal_used)))
        # Subtraction residue is kept in the gross check, labels remain inside physical units.
        r[H]=min(h-reward_close,max(0.,s[4]-(0. if spot_only else k)))
        r[W]=min(w-reward_used,max(0.,u-actual))
        r[SOLD_W]+=w-r[W]
        if r[W]<w:
            cancel(r,5)
        if actual==u and u>0.:
            cancel(r,6)
    return actual if hedge else k

@njit
def paired(s,st,fr,pe,pb,fe,fb,te,tb,day,p,m,q,r,hedge,t,tape,cursor,why):
    ke,kb=s[4]*fr,s[5]*fr
    xe,xb=ke*fe,kb*fb
    ue=sale(s,r,0,ke,pe,hedge,False)
    ub=sale(s,r,1,kb,pb,hedge,False)
    fee=p[16]*(xe+xb)*m
    ae=_slip_frac(te,day,xe)*xe
    ab=_slip_frac(tb,day,xb)*xb
    sl=(ae+ab)*m
    for a in range(2):
        k=ke if a==0 else kb
        u=ue if a==0 else ub
        y=u*(pe if a==0 else pb)
        x=xe if a==0 else xb
        logfill(tape,cursor,t,why,a,-min(s[2+a],u),-k,y,x,p[17]*y*m,p[16]*x*m,(ae if a==0 else ab)*m)
    if why==2:
        r[C4]+=xe+xb
    else:
        r[C5_PAIR]+=xe+xb
        r[CUT_E]+=xe
        r[CUT_B]+=xb
    s[4]-=ke
    s[5]-=kb
    old=s[6]
    s[6]=old-fee
    st[5]+=(s[6]-old)*q
    old=s[6]
    s[6]=old-sl
    st[7]+=(s[6]-old)*q
    gross=ue*pe+ub*pb
    for a in range(2):
        u=ue if a==0 else ub
        price=pe if a==0 else pb
        old=s[2+a]
        s[2+a]=old-u if old>=u else 0.
        st[6]+=s[2+a]*price-old*price
    old=s[7]
    s[7]=old+(gross-p[17]*gross*m)/q
    st[6]+=(s[7]-old)*q
    if s[4]+s[5]==0.:
        r[ACTUAL_EXIT]=1.
        cancel(r,6)

@njit
def backing(s,r,pe):
    return ((s[4]-r[H])-(s[2]-r[W]))*pe

@njit
def correct(s,st,r,fe,te,day,p,m,q,t,tape,cursor):
    k=min(r[H],max(0.,r[H]-r[W],s[4]-s[2]))
    if k<=0.:
        return False
    x=k*fe
    fee=p[16]*x*m
    impact=_slip_frac(te,day,x)*x*m
    old=s[6]
    s[6]=old-fee
    st[5]+=(s[6]-old)*q
    old=s[6]
    s[6]=old-impact
    st[7]+=(s[6]-old)*q
    s[4]-=k
    r[H]-=k
    r[COVER]+=k
    r[COVERED_COST]+=(fee+impact)*q
    r[DUST_COVER]+=int(x<10.)
    r[OFFGRID]+=int(k!=round(k*10000.)/10000.)
    logfill(tape,cursor,t,7,0,0.,-k,0.,x,0.,fee,impact)
    cancel(r,4)
    return True

@njit
def enforce(s,si,st,r,pe,pb,fe,fb,te,tb,day,p,m,q,alive,hedge,t,tape,cursor):
    for step in range(8):
        n,x,l=book(s,pe,pb,fe,fb,q)
        if l<=p[12]*n+0.001 or n<=0.:
            break
        need=l-p[12]*n
        if alive and x>1.:
            if r[PASSES]==0.:
                si[9]+=1
            r[PASSES]+=1.
            paired(s,st,min(x,need/0.5)/x,pe,pb,fe,fb,te,tb,day,p,m,q,r,hedge,t,tape,cursor,3)
        else:
            tot=s[2]*pe+s[3]*pb
            sell=min(need,tot)
            if tot<=0. or sell<=0.:
                break
            if r[PASSES]==0.:
                si[9]+=1
            r[PASSES]+=1.
            fr=sell/tot
            ue,ub=s[2]*fr,s[3]*fr
            sale(s,r,0,ue,pe,hedge,True)
            gross=ue*pe+ub*pb
            r[C5_SPOT]+=gross
            r[SPOT_ONLY]+=1
            for a in range(2):
                u=ue if a==0 else ub
                price=pe if a==0 else pb
                old=s[2+a]
                s[2+a]=old-u
                st[6]+=s[2+a]*price-old*price
                logfill(tape,cursor,t,4,a,-u,0.,u*price,0.,p[17]*(u*price)*m,0.,0.)
            old=s[7]
            s[7]=old+(gross-p[17]*gross*m)/q
            st[6]+=(s[7]-old)*q
        if hedge and alive:
            correct(s,st,r,fe,te,day,p,m,q,t,tape,cursor)

@njit
def check_after_sale(s,si,st,r,pe,pb,fe,fb,te,tb,day,p,m,q,alive,hedge,t,tape,cursor):
    if hedge and alive:
        if correct(s,st,r,fe,te,day,p,m,q,t,tape,cursor):
            enforce(s,si,st,r,pe,pb,fe,fb,te,tb,day,p,m,q,alive,hedge,t,tape,cursor)
        if backing(s,r,pe)>1e-8:
            cancel(r,7)


@njit
def buy_trial(s,a,du,n_spot,pe,pb,fe,fb,tab,day,p,m,q):
    b=s.copy()
    b[2+a]+=du
    b[4+a]+=du
    b[7]-=(n_spot+p[17]*n_spot*m)/q
    x=du*(fe if a==0 else fb)
    b[6]-=p[16]*x*m
    b[6]-=_slip_frac(tab,day,x)*x*m
    n,_,l=book(b,pe,pb,fe,fb,q)
    return n>0. and b[7]>=0. and l<=p[12]*n,b

@njit
def screen_buy(s,a,du,n_spot,d,pe,pb,fe,fb,tab,day,p,m,q):
    n,_,l=book(s,pe,pb,fe,fb,q)
    if n<=0. or l>p[12]*n:
        return 0.,0.,s
    ok,b=buy_trial(s,a,du,n_spot,pe,pb,fe,fb,tab,day,p,m,q)
    if ok:
        return du,n_spot,b
    f=fe if a==0 else fb
    price=pe if a==0 else pb
    lo,hi=0.,d
    for _ in range(52):
        mid=(lo+hi)*0.5
        u=mid/f
        ok,b=buy_trial(s,a,u,u*price,pe,pb,fe,fb,tab,day,p,m,q)
        if ok:
            lo=mid
        else:
            hi=mid
    u=lo/f
    ok,b=buy_trial(s,a,u,u*price,pe,pb,fe,fb,tab,day,p,m,q)
    if not ok or lo<1. or u*f<1.:
        return 0.,0.,s
    return u,u*price,b

@njit
def ceiling(s,r):
    return max(0.,min(r[W]-r[H],s[2]-s[4]))

@njit
def signal(t,s,si,r,stale,transition):
    if stale or si[3] or si[0] or transition or r[LIQ] or r[RAW_BACKING_USD]>1e-8:
        r[MISSED]=1.
        r[STALE_SIGNAL]=int(stale)
        return
    k=ceiling(s,r)
    r[SIGNAL]=k
    r[CURRENT_SIGNAL_ID]=t+1
    r[SPOT_AT_SIGNAL],r[SHORT_AT_SIGNAL],r[W_AT_SIGNAL],r[H_AT_SIGNAL]=s[2],s[4],r[W],r[H]
    r[PENDING_ETH]=k

@njit
def hedge_trial(count,s,r,pe,pb,fe,fb,tab,day,p,m,q,limit,capacity):
    k=count/10000.
    x=k*fe
    earlier=r[BUY_E]
    joined=earlier+x
    impact=(_slip_frac(tab,day,joined)*joined-_slip_frac(tab,day,earlier)*earlier)*m
    if impact<0.:
        raise ValueError('invalid incremental cost')
    fee=p[16]*x*m
    b=s.copy()
    b[4]+=k
    b[6]-=fee
    b[6]-=impact
    n,tot,l=book(b,pe,pb,fe,fb,q)
    rate=p[7]+p[8]*p[6]*(1.+p[7])
    ok=(k<=limit and x<=r[POSTED_ROOM] and x<=r[OI_ROOM] and x<=r[BAND_ROOM]
        and x<=r[SHARE_ROOM] and x<=r[CLIP_ROOM] and joined<=p[5] and b[4]*fe<=capacity
        and b[4]<=s[2] and r[H]+k<=r[W] and n>0. and b[7]>=0. and b[6]>=p[6]*tot
        and b[6]>=p[24]*min(rate*tot,p[11]*n) and tot<=(p[0]+p[1])*n
        and b[4]*fe<=0.60*tot and l<=p[12]*n)
    return ok,fee,impact,b[6]

@njit
def attempt(t,s,r,st,pe,pb,fe,fb,tab,day,p,m,q,oi,tape,cursor):
    r[RAW_AT_ATTEMPT]=backing(s,r,pe)
    if r[C4] or r[C5_PAIR] or r[C5_SPOT] or r[SELL_E] or r[COVER] or r[RAW_AT_ATTEMPT]>1e-8:
        cancel(r,8)
        return
    requested=r[PENDING_ETH]
    r[ATTEMPTED]=requested
    r[PENDING_ETH]=0.
    now=ceiling(s,r)
    r[AVAILABLE_Q]=now
    n,x,_=book(s,pe,pb,fe,fb,q)
    rate=p[7]+p[8]*p[6]*(1.+p[7])
    room=1e18 if s[6]>=p[11]*n-1. else s[6]/(rate+p[23])-x
    cap=p[4]*oi
    r[CLIP_ROOM]=p[5]-r[BUY_E]-r[SELL_E]
    r[OI_ROOM]=cap-s[4]*fe
    r[BAND_ROOM]=(p[0]+p[1])*n-x
    r[SHARE_ROOM]=(0.60*x-s[4]*fe)/0.40
    r[POSTED_ROOM]=room
    limit=min(requested,now)
    for j in range(5):
        limit=min(limit,max(0.,r[CLIP_ROOM+j])/fe)
    r[CAPPED]=limit
    mask=int(requested==limit)+2*int(now==limit)
    for j in range(5):
        if max(0.,r[CLIP_ROOM+j])/fe==limit:
            mask+=4<<j
    r[MASK]=mask
    count=int(limit*10000.)
    if (count+1)/10000.<=limit:
        count+=1
    while count>0 and count/10000.>limit:
        count-=1
    if count>0:
        ok,fee,impact,closing=hedge_trial(count,s,r,pe,pb,fe,fb,tab,day,p,m,q,limit,cap)
        if not ok:
            r[TRIAL_FAILURES]+=1.
            lo,hi=0,count
            while hi-lo>1:
                mid=(hi+lo)//2
                ok,fee,impact,closing=hedge_trial(mid,s,r,pe,pb,fe,fb,tab,day,p,m,q,limit,cap)
                if ok:
                    lo=mid
                else:
                    hi=mid
                    r[TRIAL_FAILURES]+=1.
            count=lo
    k=count/10000.
    x=k*fe
    if x>=10.:
        ok,fee,impact,closing=hedge_trial(count,s,r,pe,pb,fe,fb,tab,day,p,m,q,limit,cap)
        if ok:
            r[SUBMITTED]=k
            old=s[6]
            s[6]=old-fee
            st[5]+=(s[6]-old)*q
            old=s[6]
            s[6]=old-impact
            st[7]+=(s[6]-old)*q
            if s[6]!=closing:
                raise ValueError('hedge trial divergence')
            s[4]+=k
            r[H]+=k
            r[FILLED]=k
            r[ACTUAL_HEDGE_FEE]=fee*q
            r[ACTUAL_HEDGE_SLIP]=impact*q
            logfill(tape,cursor,t,8,0,0.,k,0.,x,0.,fee,impact)
    r[REJECTED]=requested-r[FILLED]
    r[CANCELLED]+=r[REJECTED]
    if r[REJECTED]>0.:
        r[CANCEL_REASON]=9

