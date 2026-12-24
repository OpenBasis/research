"""Produce a reviewable descendant of the verified hourly loop, never edit the original."""
from hashlib import sha256
from pathlib import Path
from textwrap import indent, dedent
import difflib

def generate(path):
    src=Path('study/engine/core.py').read_bytes()
    if sha256(src).hexdigest()!='4126aad9ffe092b75eeee44f15bea8b9086bf51716f4c3c6858eb16ad106aa3a':
        raise RuntimeError('unregistered engine')
    lines=src.decode().splitlines()
    insert={}
    def after(n,spaces,code):
        insert[n]=indent(dedent(code).strip(),' '*spaces)
    args='sf,si,st,r,pe,pb,ppe,ppb,slip_e,slip_b,day,params,cost_mult,q,alive,hedge,t,tape,cursor'
    after(88,8,'''
        r=tr[t]
        r[W],r[H],r[PENDING_ETH]=labels[0],labels[1],labels[2]
        transition=si[3] != int(ovl[t,3]>0.)
        if r[PENDING_ETH]>0.:
            r[STORED_Q]=r[PENDING_ETH]
            r[CURRENT_SIGNAL_ID]=((t-1)//24)*24+1
            if t%24==0:
                r[EXPIRED]=r[PENDING_ETH]
                r[PENDING_ETH]=0.
        if not np.isfinite(panel[t,8]) or not np.isfinite(panel[t,9]) or min(panel[t,8],panel[t,9])<0.:
            raise ValueError("unknown open interest")
    ''')
    after(146,16,'''
        if not np.isfinite(u_new) or u_new<0.:
            raise ValueError("invalid accrued spot")
        r[W]=min(u_new,max(0.,r[W]+(u_new-u_old)))
    ''')
    after(169,8,'r[SIGNED_W_BEFORE]=r[W]-r[H]')
    after(172,12,'''
        r[VOID_ETH],r[VOID_BTC]=sf[4],sf[5]
        r[H]=0.
        cancel(r,1)
    ''')
    after(205,24,'r[REFUND0+slot]=amt\nr[FAILURES]+=1')
    after(220,24,'r[CREDIT0+slot]=credit\nr[REFUND0+slot]=excess')
    after(234,16,'''
        log_shorts(tape,cursor,t,6,sf,ppe,ppb,slip_e,slip_b,day,params,cost_mult)
        r[H]=0.
        r[LIQ]=1.
        cancel(r,2)
    ''')
    after(261,8,'''
        r[DECISION]=nav
        r[CARRY]=panel[t,12]
        r[DELAY]=lat
        r[PRINCIPAL_BEFORE_ACTIONS]=backing(sf,r,pe)
        if r[PRINCIPAL_BEFORE_ACTIONS]>1e-8:
            cancel(r,7)
        if stale:
            r[STALE_DEFICIT]=max(0.,r[H]-r[W],sf[4]-sf[2])
    ''')
    after(270,20,'r[REARM]=1.')
    after(277,16,'''
        r[HALT]=1.
        cancel(r,3)
        log_shorts(tape,cursor,t,5,sf,ppe,ppb,slip_e,slip_b,day,params,cost_mult)
        r[W]=0.
        r[H]=0.
    ''')
    after(302,24,'r[WITHDRAWAL]=e_old')
    after(309,24,'logfill(tape,cursor,t,5,a,-u,0.,notional,0.,cost,0.,0.)')
    after(318,12,f'''
        check_after_sale({args})
        if r[COVER]>0.:
            nav=book(sf,pe,pb,ppe,ppb,q)[0]
    ''')
    after(346,16,'r[RAW_E],r[RAW_B]=want_e,want_b')
    after(363,16,'r[WANT_E],r[WANT_B],r[PLAN_E],r[PLAN_B]=want_e,want_b,plan_e,plan_b')
    after(404,28,'r[REQUEST]=amt')
    after(407,32,'r[IMMEDIATE]=amt')
    after(419,36,'r[REQUEST_SLOT]=slot+1')
    after(421,36,'r[OVERFLOW]=amt')
    after(435,24,'r[WITHDRAWAL]=excess')
    after(456,28,f'''
        paired(sf,st,fr,pe,pb,ppe,ppb,slip_e,slip_b,day,params,cost_mult,q,r,hedge,t,tape,cursor,2)
        check_after_sale({args})
    ''')
    after(476,24,'''
        if (phase==0 and d_usd<0.) or (phase==1 and d_usd>0.):
            r[BEFORE_ORDINARY_E+a]=want-cur
            r[EXECUTION_D_USD_E+a]=d_usd
            r[ORDINARY_CLIP_E+a]=int(abs(want-cur)>clip)
    ''')
    after(493,28,'r[ROOM_E+a]=room\nr[ORDINARY_ROOM_E+a]=int(room<d_usd)')
    after(504,28,'r[CASH_E+a]=sf[7]*q\nr[ORDINARY_CASH_E+a]=int(sf[7]*q<n_spot+spot_cost)')
    after(511,28,'''
        trial=sf
        if screen:
            r[SCREEN_E+a]=du*pp
            du,n_spot,trial=screen_buy(sf,a,du,n_spot,d_usd,pe,pb,ppe,ppb,tab,day,params,cost_mult,q)
            r[REFUSED_E+a]=r[SCREEN_E+a]-du*pp
            if du<=0.:
                continue
            spot_cost=params[17]*n_spot*cost_mult
    ''')
    after(536,28,'''
        if screen:
            for j in range(C.NSF):
                if sf[j]!=trial[j]:
                    raise ValueError('screen trial divergence')
        logfill(tape,cursor,t,1,a,du,du,n_spot,n_perp,spot_cost,fee,sl)
        r[BUY_E+a]+=n_perp
    ''')
    after(547,28,'sold=sale(sf,r,a,du,p,hedge,False)')
    after(572,28,f'''
        logfill(tape,cursor,t,1,a,-min(du,u_old),-du,n_spot,n_perp,cost,fee,sl)
        r[SELL_E+a]+=n_perp
        check_after_sale({args})
    ''')
    after(627,12,f'''
        enforce({args})
        if hedge and r[PENDING_ETH]>0. and alive and si[0]==0 and t%24!=0:
            attempt(t,sf,r,st,pe,pb,ppe,ppb,slip_e,day,params,cost_mult,q,panel[t,8],tape,cursor)
            if r[FILLED]>0.:
                npass=r[PASSES]
                enforce({args})
                r[POST_CUT]=r[PASSES]-npass
    ''')
    after(655,8,'''
        r[RAW_BACKING_USD]=backing(sf,r,pe)
        if r[RAW_BACKING_USD]>1e-8:
            cancel(r,7)
        if hedge and t%24==0:
            signal(t,sf,si,r,stale,transition)
        labels[0],labels[1],labels[2]=r[W],r[H],r[PENDING_ETH]
        r[COMPLETE]=1.
    ''')
    out=['from policy import *','from engine.core import _slip_frac','@njit']
    for j in range(77,658):
        text=lines[j-1]
        if j==79:
            text=text.replace('record):','record, hedge, screen, labels, tr, tape, cursor):')
        if j==559:
            text=text.replace('du * p','sold * p')
        if not (454<=j<=456 or 574<=j<=627):
            out.append(text)
        if j in insert:
            out.append(insert[j])
    result='\n'.join(out)+'\n'
    compile(result,str(path),'exec')
    path.write_text(result)
    path.with_suffix('.diff').write_text(''.join(difflib.unified_diff(
        src.decode().splitlines(True)[76:],result.splitlines(True),fromfile='registered core.py:77',tofile='operated.py')))

