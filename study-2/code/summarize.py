"""Sealed comparisons, scopes and uncertainty. Input contains the complete signed and adverse evidence."""
from pathlib import Path
import json,sys,csv,collections,math
from build import configure,digest,dump,verify,now,HERE
from criteria import gates
from measure import row
from delay import compare

PAIRS={'B-A':'BA','C-A':'CA','D-C':'DC','D-B':'DB'}
KEYS=('growth cumulative risk active_risk max_risk deployment matched drawdown equity_cost gross_turnover '
      'reversals overlap_eth overlap_btc cross_only time_out halts topups buys C4 C5 C5_spot fills '
      'forced_covers signed_units signed_usd mean_abs_units mean_abs_usd').split()

def numeric(r):
    d={k:r[k] for k in KEYS if r[k] is not None}
    for key in ('streams','price_split'):
        d.update(r[key])
    for key in ('edge','event_gain','trough','amplification','extension'):
        if r.get(key) is not None:
            d[key]=r[key]
    return d

def contrasts(g):
    nums={k:numeric(r) for k,r in g.items()}
    common=sorted(set.intersection(*(set(d) for d in nums.values())))
    result={k:{m:nums[x][m]-nums[y][m] for m in common} for k,(x,y) in PAIRS.items()}
    result['interaction']={m:result['D-C'][m]-result['B-A'][m] for m in common}
    flags={}
    for k,(x,y) in PAIRS.items():
        flags[k]=dict(halt='both' if g[x]['halts'] and g[y]['halts'] else x if g[x]['halts'] else y if g[y]['halts'] else 'neither',
              new_halt_labels=sorted(set(g[x]['halt_labels'])-set(g[y]['halt_labels'])),
              avoided_halt_labels=sorted(set(g[y]['halt_labels'])-set(g[x]['halt_labels'])),
              new_liquidations=sorted(set(g[x]['liquidations'])-set(g[y]['liquidations'])),
              avoided_liquidations=sorted(set(g[y]['liquidations'])-set(g[x]['liquidations'])))
    return dict(level_differences=result,transitions=flags)

def stats(values):
    a=np.array(values,dtype=float)
    q=np.quantile(a,[.01,.05,.5,.95,.99],method='linear')
    return dict(n=len(a),minimum=a.min(),maximum=a.max(),mean=a.mean(),p1=q[0],p5=q[1],p50=q[2],p95=q[3],p99=q[4],
        negative=int((a<0).sum()),zero=int((a==0).sum()),positive=int((a>0).sum()),
        below_zero=float((a<0).mean()),equal_zero=float((a==0).mean()),above_zero=float((a>0).mean()),
        tails_span_zero=bool(q[1]<0<q[3]))

def aggregate_paths(paths,diff):
    levels={a:[numeric(g[a]) for g in paths] for a in 'ABCD'}
    changes={k:[d['level_differences'][k] for d in diff] for k in [*PAIRS,'interaction']}
    blocks={}
    for a in 'ABCD':
        r=[g[a] for g in paths]
        def total(key):
            return sum(v[key] for v in r)
        blocks[a]=dict(join_hours=total('joins'),labels=total('labels'),reversal_hours=total('reversals'),
           reversal_hours_on_join=total('at_join_reversals'),halt_events=total('halts'),
           halt_events_on_join=total('at_join_halts'),absolute_price_change_share=total('join_move')/total('all_move'),
           hour_share=total('joins')/total('labels'),
           reversal_share=None if total('reversals')==0 else total('at_join_reversals')/total('reversals'),
           halt_paths=sum(bool(v['halts']) for v in r),paths_with_reversals=sum(bool(v['reversals']) for v in r),
           positive_cost_paths=sum(v['equity_cost']>0 for v in r))
    distributions={}
    for k,dd in {**levels,**changes}.items():
        distributions[k]={key:stats([d[key] for d in dd if key in d]) for key in sorted(set.union(*(set(m) for m in dd)))}
    reserve=stats([g['A']['reserve'] for g in paths])
    tails={}
    for k,(x,y) in PAIRS.items():
        tails[k]=dict(marginal_difference=distributions[x]['growth']['p5']-distributions[y]['growth']['p5'],
             paired_difference_p5=distributions[k]['growth']['p5'],
             halt_counts=dict(collections.Counter(d['transitions'][k]['halt'] for d in diff)),
             growth_signs_differ=sum(g[x]['growth']*g[y]['growth']<0 for g in paths))
    for a in 'ABCD':
        tails[a+'-reserve']=dict(marginal_difference=distributions[a]['growth']['p5']-reserve['p5'],
                                 paired_difference_p5=distributions[a]['edge']['p5'])
    return dict(reserve=reserve,distributions=distributions,tails=tails,joins=blocks)

def stress_report(rows):
    results={}
    for kind in ('paired','own'):
        for a in ('ABCD' if kind=='paired' else 'BCD'):
            r=[g for g in rows if g['arm']==a and g['kind']==kind]
            verify(bool(r),'no stresses')
            families={}
            for fam in sorted({g['family'] for g in r}):
                subset=[g for g in r if g['family']==fam]
                worst=min(subset,key=lambda d:d['trough'])
                families[fam]=dict(n=len(subset),worst_case=worst['case'],trough=worst['trough'],
                    terminal=min(g['cumulative'] for g in subset),
                    largest_amplification=max((g['amplification'] for g in subset if g['amplification'] is not None),default=None),
                    outages_margin=min((g['anchor_bound']+min(g['trough'],g['cumulative']) for g in subset),default=None) if fam=='F4' else None,
                    halts=sum(g['halts'] for g in subset),rearms=sum(len(g['rearms']) for g in subset),
                    liquidations=sum(len(g['liquidations']) for g in subset),failures=sum(g['failures'] for g in subset),
                    failures_requested=sum(g['failures_requested'] for g in subset),inactive=sum(g['anchor_inactive'] for g in subset),
                    shifts=sum(g['shifted'] for g in subset),duplicated=sum(g['duplicate'] for g in subset),
                    inherited_ticket=sum(g['anchor_ticket']>0 for g in subset),cancellations=sum(g['cancelled_eth']>0 for g in subset),
                    breaches=[g['case'] for g in subset if not g['stress_ok']],untested=[g['case'] for g in subset if not g['coverage']])
            results[kind+'_'+a]=families
    return results

def finalize(build,read,out):
    global np
    out.mkdir(exist_ok=False)
    configure(out)
    import numpy as np
    runs=build/'evidence'
    table=read/'tables'
    stage=json.loads((build/'execution.json').read_text())
    verify(stage.get('success') and stage['mode']=='candidate','completed build')
    for name,sha in stage['code'].items():
        verify(digest(HERE/name)==sha,'calculation revision '+name)
    for name,sha in json.loads((build/'manifest.json').read_text()).items():
        verify(digest(runs/name)==sha,name)
    g=collections.defaultdict(dict)
    errors=collections.Counter()
    rows=[]
    transfers=[]
    seen=set()
    with (runs/'cases.jsonl').open() as cases,(table/'measurements.jsonl').open() as obs:
        import itertools
        for a,b in itertools.zip_longest(cases,obs):
            e,r=json.loads(a),json.loads(b)
            verify(all(e[k]==r[k] for k in ('arm','kind','case')) and e['final_nav']==r['end_nav'],'case ordering')
            key=(e['kind'],e['case'],e['arm'])
            verify(key not in seen,'duplicate case')
            seen.add(key)
            for k,v in e['errors'].items():
                errors[k]=max(errors[k],v)
            if r['kind']!='own':
                g[(r['kind'],r['case'])][r['arm']]=r
            rows.append(r)
            if r['family'] in ('F1','F8'):
                transfers.append((e['meta'],r))
    verify(all(set(x)==set('ABCD') for x in g.values()),'paired support')
    verify(collections.Counter(k for k,n in g)==dict(history=1,sensitivity=7,paired=672,path=1000),'coverage')
    dump(out/'transfer_comparisons.json',compare(transfers))
    stress=stress_report(rows)
    dump(out/'stress.json',stress)
    paths=[]
    diffs=[]
    issues=[]
    uncovered=[]
    newliq=[]
    obs={a:[] for a in 'ABCD'}
    with (out/'contrasts.jsonl').open('x') as f:
        for (kind,name),arms in g.items():
            d=contrasts(arms)
            if kind=='path':
                paths.append(arms)
                diffs.append(d)
                verify(len({x['reserve'] for x in arms.values()})==1,'reserve mismatch')
            f.write(row(dict(case=name,kind=kind,**d)))
            if kind!='sensitivity' and d['transitions']['B-A']['new_liquidations']:
                newliq.append(name)
    for v in rows:
        a=v['arm']
        if not v['fresh_safe'] or not v.get('stress_ok',True) or not v['coverage']:
            obs[a].append([v['kind'],v['case']])
        if a=='B' and v['kind']!='sensitivity':
            if not v['fresh_safe'] or not v.get('stress_ok',True):
                issues.append([v['kind'],v['case']])
            if not v['coverage'] or v.get('selection_missing'):
                uncovered.append([v['kind'],v['case']])
    distribution=aggregate_paths(paths,diffs)
    dump(out/'paths.json',distribution)
    main=g[('history','base_2000000')]
    a,b=main['A'],main['B']
    reserve=json.loads((runs/'history_A.json').read_text())['periods']['full']['reserve_annualized']
    marginal=distribution['distributions']['B']['growth']['p5']
    rp=distribution['reserve']['p5']
    ha,hb=[distribution['joins'][j]['halt_paths'] for j in 'AB']
    safe=False if issues or newliq else None if uncovered else True
    decision=gates(a,b,reserve,marginal,rp,ha,hb,safe)
    status='rejected' if False in decision.values() else 'inconclusive' if None in decision.values() else 'all conditions met'
    result=dict(primary='B-A',gates=decision,measurement=status,capital=2e6,hours=30504,rows=len(rows),
                coverage=uncovered,breaches=issues,all_arms_flags=obs,additional_liquidations=newliq,errors=dict(errors),
                historical={j:numeric(v) for j,v in main.items()},joint=json.loads((table/'joint.json').read_text()),
                full_contrasts=contrasts(main),reserve=reserve,paths_halted=[ha,hb],marginal_p5=[marginal,rp],
                wealth=[a['end_nav'],b['end_nav']],growth_tie=bool(a['growth']==b['growth']),
                risk_reduction=1.-b['risk']/a['risk'] if a['risk'] else None,
                own_active_reduction=1.-b['active_risk']/a['active_risk'] if a['active_risk'] else None,
                retention={k:b[k]/a[k] if a[k] else None for k in ('deployment','matched')},
                screen_then_cut=[[x['case'],x['arm'],x['screened_reversal_labels']] for x in rows if x['screened_reversal_labels']],
                masked_sales=[[x['case'],x['arm'],x['corrected_proceeds']] for x in rows if x['corrected_proceeds']],
                high_watermark_clones='Halt intervals use recorded closes since re-arm, including parent history through the anchor. Decision high is recorded separately. Stress drawdown uses post-anchor closes. See drawdown_including_anchor for the extended window.',
                checksums=dict(capture=digest(build/'manifest.json'),measures=digest(table/'measurements.jsonl')))
    dump(out/'decision.json',result)
    dump(out/'sensitivity.json',{name:{k:numeric(v) for k,v in arms.items()} for (kind,name),arms in g.items() if kind=='sensitivity'})
    dump(out/'manifest.json',{p.name:digest(p) for p in out.iterdir() if p.is_file()})
    print(now(),status,decision,len(rows),flush=True)

if __name__=='__main__':
    finalize(*(Path(p).resolve() for p in sys.argv[1:]))

