"""Fetch dated public evidence with curl. Never reuse an existing output directory."""
import datetime, hashlib, json, os, pathlib, subprocess, sys
from urllib.parse import urlparse
import capture_support as base

URLS={
 'D8_DTB3.csv':'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTB3',
 'D11_funding.html':'https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding',
 'D11_fees.html':'https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees',
 'D11_liquidations.html':'https://hyperliquid.gitbook.io/hyperliquid-docs/trading/liquidations',
 'D11_margining.html':'https://hyperliquid.gitbook.io/hyperliquid-docs/trading/margining',
 'F8_HL_incidents.json':'https://hyperliquid.statuspage.io/api/v2/incidents.json',
 'F8_HL_maintenance.json':'https://hyperliquid.statuspage.io/api/v2/scheduled-maintenances.json',
 'F8_HL_history.html':'https://hyperliquid.statuspage.io/history',
 'F8_HL_Dec05.html':'https://hyperliquid.statuspage.io/incidents/vhxhq0jcyvsr',
 'F8_HL_Dec12.html':'https://hyperliquid.statuspage.io/incidents/px4kqhg41zh8',
 'F8_ARB_Q3.html':'https://status.arbitrum.io/history/2',
 'F8_ARB_Q4.html':'https://status.arbitrum.io/history/1',
}
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def fetch(p,name,url):
    target=p/name
    args=['curl','-q','--silent','--show-error','--proto','=https','--location','--max-redirs','4','--connect-timeout','12','--max-time','42','--output',str(target),'--write-out','%{http_code} %{url_effective}',url]
    start=now()
    proc=subprocess.run(args,capture_output=True,text=True)
    status,_,actual=proc.stdout.partition(' ')
    item={'start_utc':start,'retrieved_utc':now(),'url':url,'method':'GET','effective_url':actual,'status':int(status or 0),'transport':'curl','client_exit':proc.returncode}
    if proc.stderr: item['note']=proc.stderr[:250]
    if target.is_file():
        payload=target.read_bytes()
        item.update(file=name,bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest())
        if status=='200' and not proc.returncode:
            try:
                if name.startswith('D8'):
                    flat,meta=base.treasury(payload)
                    base.save(p/'normalized/fred/DTB3.csv',flat)
                    item['coverage']=meta
                if name.endswith('.json'): item['keys']=list(json.loads(payload))
                if name.endswith('.html') and b'html' not in payload[:4096].lower(): item['note']='Check whether endpoint returned Markdown or a challenge'
            except (KeyError,ValueError,TypeError,StopIteration) as error: item['note']=str(error)
    with (p/'requests.jsonl').open('a') as log:
        print(json.dumps(item,sort_keys=True),file=log)
    print(name,status,proc.returncode,item.get('note',''),flush=True)
if __name__=='__main__':
    os.umask(0o077)
    dest=base.prepare(sys.argv[1])
    for name,url in URLS.items():
        fetch(dest,name,url)
