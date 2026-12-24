"""Compare the four F8 gap treatments and the separate matched dated exercise."""
from build import verify

GAP={'F8_delay_4h_gap+15':(4,0),'F8_delay_8h_gap+15':(8,0),
     'F8_failed_topup_x1_gap+15':(2,1),'F8_failed_topup_x2_gap+15':(2,2)}

def contrast(x,y,exercise):
    verify(all(x[k]==y[k] for k in ('kind','arm','opening','anchor','asset','market_overlay_sha256')),
           ('unmatched transfer case',x['case'],y['case']))
    verify(x['labels']==y['labels']==168 and y['route']==2 and y['failures_requested']==0,
           'transfer reference or horizon')
    return dict(exercise=exercise,kind=x['kind'],arm=x['arm'],anchor=x['anchor'],opening=x['opening'],
                alternative=x['case'],reference=y['case'],delay_hours=x['route'],reference_hours=y['route'],
                failed_actual=x['failures'],failed_requested=x['failures_requested'],
                reference_failures=y['failures'],coverage=x['coverage'] and y['coverage'],
                alternative_ok=x['stress_ok'],reference_ok=y['stress_ok'],
                end_nav_delta_usd=x['end_nav']-y['end_nav'],
                event_return_delta_bp=10000*(x['event_gain']-y['event_gain']),
                terminal_delta_bp=10000*(x['cumulative']-y['cumulative']),
                trough_return_delta_bp=10000*(x['trough']-y['trough']))

def compare(samples):
    groups={}
    for meta,r in samples:
        name=meta['scenario']
        if name=='F1_gap_market_+15' and r['route']==2:
            event,variant='market_gap','reference'
        elif name in GAP:
            verify((r['route'],r['failures_requested'])==GAP[name],'gap route')
            event,variant='market_gap',name
        elif name.startswith('F8_census_'):
            event,tag=name.rsplit('_delay',1)
            variant=r['route']
            verify(variant in (2,8) and tag==str(variant)+'h','census route')
        else:
            verify(r['family']=='F1','unrecognized transfer scenario')
            continue
        verify(r['anchor']==meta['anchor_used'] and r['route']==meta['latency'] and
               r['asset']=='ETH+BTC' and meta['event_hours']==1,'anchor or treatment mismatch')
        key=(event,r['kind'],r['arm'],r['anchor'],meta['anchor_requested'],
             meta['anchor_label'],tuple(meta['selection_labels']))
        group=groups.setdefault(key,{})
        verify(variant not in group,('duplicate transfer',key,variant))
        group[variant]=r
    gap,census=[],[]
    for (event,kind,arm,h,requested,label,choices),group in groups.items():
        if event=='market_gap':
            verify(set(group)==set(GAP)|{'reference'},'incomplete gap set')
            pairs=[(group[name],group['reference']) for name in GAP]
            target=gap
        else:
            verify(set(group)=={2,8},'incomplete event pair')
            pairs=[(group[8],group[2])]
            target=census
        for x,y in pairs:
            target.append(dict(contrast(x,y,event),requested_anchor=requested,
                               selection_label=label,selection_labels=choices))
    for kind in ('paired','own'):
        for arm in ('ABCD' if kind=='paired' else 'BCD'):
            verify([sum(r['kind']==kind and r['arm']==arm for r in rows)
                    for rows in (gap,census)]==[40,16],('transfer support',kind,arm))
    verify((len(gap),len(census))==(280,112),'transfer count')
    return dict(gap_relative_to_F1_2h=gap,census_8h_relative_to_2h=census)
