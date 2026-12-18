"""Verify captured pages and timing, without computing portfolio results.
Usage: python3 -B verify_capture.py CAPTURE_DIRECTORY PATH_TO_V1
"""
import sys,json,hashlib,datetime as dt
from pathlib import Path
from collections import Counter,defaultdict
import capture_hourly as h
import capture_support as a
def read(p): return json.loads(p.read_bytes())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def compare(x,y):
    # Return timestamps only, and never a value-based choice of cutoff.
    return {"added":sorted(y.keys()-x.keys()),"removed":sorted(x.keys()-y.keys()),
            "revised":sorted(k for k in (x.keys()&y.keys()) if x[k]!=y[k])}
def verify(root,v1):
    raw=v1/"data/raw"
    a.insist(sha(v1/'DESIGN.md')=='8e5010524e7b34c0c89bfe758067ef92db6ee52db682f23eae87ef09bd657e32','Unexpected V1 identity')
    review={"window":{"first":h.utc(h.START),"last":h.utc(h.END),"time_convention":"V1 settlement labels, UTC","scheduled":1+(h.END-h.START)//3600,"additional":1+(h.END-h.EXTENSION)//3600},
            "source_receipts":{},"hourly":{},"other":{}}
    ledgers={}
    for folder in ('hourly','support','documents','route'):
        location=root/folder
        ledger=location/('provenance.jsonl' if folder=='hourly' else 'requests.jsonl')
        entries=[json.loads(line) for line in ledger.read_text().splitlines()]
        ok=0
        for item in entries:
            if "file" in item:
                path=location/item["file"]
                a.insist(path.resolve().is_relative_to(location.resolve()),"Invalid receipt path")
                a.insist(path.stat().st_size==item["bytes"] and sha(path)==item["sha256"],str(path))
            if item.get("code",item.get("status",0))==200 and "file" in item and not item.get("client_exit"):
                ok+=1
        ledgers[folder]=entries
        review["source_receipts"][folder]=dict(requests=len(entries),successful=ok,failed=len(entries)-ok,ledger_sha256=sha(ledger))
    base=root/"hourly"
    coverage=read(base/'coverage.json')
    a.insist(coverage['provenance_sha256']==sha(base/'provenance.jsonl'),"Hourly log integrity failure")
    sets=[]
    for src in ('D1','D2'):
        for asset in ('ETH','BTC'):
            k=src+'_'+asset
            summary=coverage['streams'][k]
            a.insist(not summary['problems'] and not summary["conflicts"],k)
            normal=base/summary["normalized"]["file"]
            a.insist(sha(normal)==summary["normalized"]["sha256"],"Normalized file changed "+k)
            # Directly recover the V1 clock keys independently of the downloader.
            def label(row):
                return row["time"]//3600000*3600 if src=='D1' else row[0]+3600
            def rows_keyed(rows):
                result={label(r):r for r in rows}
                a.insist(len(result)==len(rows),"Duplicate "+k)
                return result
            current=rows_keyed(read(normal))
            original=rows_keyed(read(raw/normal.relative_to(base/"normalized")))
            pages=[row for row in ledgers["hourly"] if row["source"]==src and row["coin"]==asset and row.get("status")==200]
            expected=list(h.pages(src,asset))
            a.insist(len(pages)==len(expected),k+" page count")
            from_raw={}
            for request,rec in zip(expected,pages):
                a.insist(all(request[x]==rec[x] for x in request),"Unexpected request")
                for row in read(base/rec["file"]):
                    t=label(row)
                    if rec['source_start_s']<=t-h.LAG[src]<rec['source_stop_exclusive_s']:
                        a.insist(from_raw.setdefault(t,row)==row,"Duplicate conflict")
            a.insist(from_raw==current,"Raw page mismatch "+k)
            a.insist(h.START in current and h.END in current and max(current)==h.END,"Bad endpoint "+k)
            labels={t for t in current if h.START<=t<=h.END}
            sets.append(labels)
            def clip(rows):
                return {h.utc(t):r for t,r in rows.items() if h.START<=t<h.EXTENSION}
            change=compare(clip(original),clip(current))
            def relevant(r):return [r["time"],r["fundingRate"],r["premium"]] if src=="D1" else [r[0],r[4]]
            active=compare({k:relevant(r) for k,r in clip(original).items()},{k:relevant(r) for k,r in clip(current).items()})
            stale=[h.utc(t) for t in range(h.START,h.END+1,3600) if t not in labels]
            a.insist(stale==summary['segments']['original']['missing_labels']+summary['segments']['extension']['missing_labels'],"Gap census "+k)
            review["hourly"][k]=dict(observed=len(labels),missing_utc=stale,original_record_changes=change,policy_field_changes=active,
                pages=len(pages),conflicts=0,identical_duplicates=len(summary['duplicates']),
                opening_source_stamp=current[h.START]['time'] if src=='D1' else current[h.START][0],
                closing_source_stamp=current[h.END]['time'] if src=='D1' else current[h.END][0],
                source_units="epoch ms" if src=='D1' else "candle start epoch seconds")
    review["joint_observed"]=len(set.intersection(*sets))
    main=root/'support/normalized'
    for name in a.POOLS:
        rel='defillama/'+name+'.json'
        old=read(raw/rel)['data']
        rows=read(main/rel)['data']
        def dates(r):return {v['timestamp']:v.get('apy') for v in r if a.epoch(v['timestamp'])<h.EXTENSION-3600}
        def eligible(r):
            return sum(1 for v in r if v.get('apy') is not None and a.epoch(v['timestamp'])<h.END)
        ok=[r for r in rows if r.get('apy') is not None]
        item=dict(first_eligible=h.utc((int(a.epoch(ok[0]['timestamp']))//3600+1)*3600),
                  last_sample=ok[-1]['timestamp'],count=eligible(rows),timestamp_or_field_changes=compare(dates(old),dates(rows)))
        review['other'][name]=item
    for name in ('liquidity_by_coin','open_interest'):
        file='hl_stats/'+name+'.json'
        def select(obj,c):
            d=obj['chart_data']
            rows=d[c] if isinstance(d,dict) else [i for i in d if i['coin']==c]
            return {r['time']:r for r in rows}
        o=read(raw/file)
        n=read(main/file)
        for c in ('ETH','BTC'):
            old=select(o,c)
            new=select(n,c)
            review["other"][name+'_'+c]={"latest_utc":a.iso(a.stats_day(max(new))),"dates":len(new),
                "changes":compare(old,new),"internal_calendar_gaps":int((a.stats_day(max(new))-a.stats_day(min(new)))/86400)+1-len(new),
                "carried_hours_per_V1_flag":sum(t>a.stats_day(max(new))+172800 for t in range(h.START,h.END+1,3600))}
    for c in ('ETH','BTC'):
        rows=read(main/f"hyperliquid/candles1h_{c}.json")
        review["other"]["D3_"+c]=dict(observations=len(rows),first_start=h.utc(rows[0]["t"]//1000),last_start=h.utc(rows[-1]["t"]//1000))
    docs=root/"documents"
    dtb,meta=a.treasury((docs/"D8_DTB3.csv").read_bytes())
    a.insist(dtb==(docs/"normalized/fred/DTB3.csv").read_bytes(),"FRED failed")
    review["other"]["D8"]=meta
    d10=read(root/"route/D10-candidate.json")
    a.insist(len(d10["block_timestamps"])==61,"Missing consecutive timestamps")
    a.insist(d10["sample"]==a.iso(a.SAMPLE),"Wrong D10 date")
    for tx in d10["attempted"]:
        node=ledgers["route"][tx["ledger_reply"]-1]
        a.insist(len(read(root/"route"/node["file"]))==tx["records"],"Mismatched ledger reference")
    review['other']['D10']=dict(sample=d10['sample'],logs=d10['logs_in_window'],queried=len(d10["attempted"]),timestamps=len(d10['block_timestamps']),linkage='See route_evidence.json for mechanical checks. Manual review pending.')
    review['other']['D11']=sorted(i.name for i in docs.glob('D11*html'))
    a.insist(len(review['other']['D11'])==4 and (root/"route/normalized/hyperliquid/meta.json").exists(),'D11 coverage')
    entries=read(docs/'F8_HL_maintenance.json')["scheduled_maintenances"]
    review["other"]["maintenance_for_review"]=[{'id':i['id'],'scheduled':i['scheduled_for'],'name':i['name']} for i in entries if h.EXTENSION<=a.epoch(i['scheduled_for'])<=h.END]
    review['scope']='Data inventory only. No strategy calculations, audit verdict, or design seal.'
    return review
if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),sort_keys=True,indent=2))
