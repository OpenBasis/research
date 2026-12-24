"""Offline synthetic regression checks for the reporting layer only."""
from pathlib import Path
from types import SimpleNamespace
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import measure
from delay import GAP, compare
from build import verify

def halts():
    # Keep this independent of compiled policy imports. Only the three named fields are read.
    measure.np=np
    measure.P=SimpleNamespace(DECISION=0,HALT=1,REARM=2)
    parent=dict(nav=np.array([180,120,130,129,126,800]),
                rearm=np.array([0,1,0,0,0,1]),reversals=np.array([1,1,1,1,1,1]),
                charges=np.array([16,9,8,2,3,300]))
    # First-hour shock, re-arm, new peak and later halt. A post-anchor parent observation must not leak.
    nav=np.array([99.,98,104,102,92])
    trace=np.array([[101,1,0],[98,0,1],[104,0,0],[102,0,0],[94,1,0]])
    f=np.zeros((5,10))
    f[:,8]=[135,98,105,105,105]
    st=np.zeros((5,11))
    st[:,5]=[-4,-5,-6,-7,-8]
    st[:,8]=-1
    a,b=measure.events(trace,f,nav,st,5,np.array([1,1,1,1,1]),parent)
    verify(a==dict(label=5,peak_label=2,decision_high=135,decision=101,recorded_peak=130,
             costs_through_halt=10,reversals_between=2,rearm_search_start=1,
             anchor_to_halt_cost_usd=5,inherited_peak_to_anchor_cost_usd=5),'first-hour halt')
    verify(b==dict(label=9,peak_label=7,decision_high=105,decision=94,recorded_peak=104,
             costs_through_halt=17,reversals_between=1,rearm_search_start=6,
             anchor_to_halt_cost_usd=35,inherited_peak_to_anchor_cost_usd=0),'re-armed halt')
    w=measure.stress_windows(nav,126)
    verify(w['drawdown_post_anchor_closes']==1.-92/104 and
           w['drawdown_including_anchor']==1.-92/126,'drawdown windows')

def transfers():
    def sample(kind,arm,h,name,delay,failures):
        meta=dict(scenario=name,anchor_requested=h,anchor_used=h,latency=delay,
                  anchor_label='selection',selection_labels=['selection'],event_hours=1)
        r=dict(kind=kind,arm=arm,anchor=h,case=name,asset='ETH+BTC',route=delay,
               failures_requested=failures,failures=failures,market_overlay_sha256='same',
               family=name[:2],coverage=True,stress_ok=True,opening=1000,labels=168,
               end_nav=1000-delay,event_gain=0.,cumulative=-delay/1000,trough=-delay/100.)
        return meta,r
    rows=[]
    for kind,arms in [('paired','ABCD'),('own','BCD')]:
        for arm in arms:
            for anchor in range(10):
                rows.append(sample(kind,arm,anchor,'F1_gap_market_+15',2,0))
                for name,(d,budget) in GAP.items():
                    rows.append(sample(kind,arm,anchor,name,d,budget))
            for n in range(16):
                for d in [2,8]:
                    rows.append(sample(kind,arm,n,f'F8_census_case{n}_delay{d}h',d,0))
    d=compare(rows[::-1])
    gap,census=d['gap_relative_to_F1_2h'],d['census_8h_relative_to_2h']
    verify(len(gap)==280 and len(census)==112 and census[0]['terminal_delta_bp']==-60
           and census[0]['trough_return_delta_bp']==-600 and gap[0]['end_nav_delta_usd']==-2,
           'support and signed differences')
    for bad in [rows[1:],rows+[rows[0]],[(rows[0][0],dict(rows[0][1],labels=167))]+rows[1:],
                [(rows[0][0],dict(rows[0][1],market_overlay_sha256='changed'))]+rows[1:],
                [(dict(rows[0][0],anchor_label='unmatched'),rows[0][1])]+rows[1:]]:
        try:
            compare(bad)
        except RuntimeError:
            continue
        raise RuntimeError('invalid pair accepted')

if __name__=='__main__':
    halts()
    transfers()
    print('PASS: first-hour halt, later re-armed halt, drawdown windows, signed transfer effects and five invalid match tests.')
