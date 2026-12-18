"""Verify the additional, preselected D10 transfer window from raw records.
This is a source linkage check. It makes no claim about end-to-end delay.
"""
from pathlib import Path
import json, sys, hashlib
from collections import Counter
import capture_support as a

def read(path):
    return json.loads(path.read_bytes())
def inspect(path):
    items=[json.loads(line) for line in (path/'requests.jsonl').read_text().splitlines()]
    bodies={}
    for i,rec in enumerate(items,1):
        if rec.get("code")!=200:
            continue
        p=path/rec['file']
        a.insist(hashlib.sha256(p.read_bytes()).hexdigest()==rec['sha256'],'Invalid response hash')
        bodies[i]=(json.loads(rec['body']),read(p))
    windows=read(path/'D10-candidate.json')
    hashes={}
    for k,(req,raw) in bodies.items():
        if req.get('method')=='eth_getBlockByNumber':
            hashes[int(raw["result"]["number"],16)]=int(raw["result"]["timestamp"],16)
    lo=windows['first_block']
    a.insist(hashes[lo]<=a.SAMPLE<hashes[lo+1],"Window origin")
    a.insist([hashes[k] for k in range(lo,lo+61)]==windows['block_timestamps'],"Block sequence")
    pulls=[(req,raw) for req,raw in bodies.values() if req.get('method')=='eth_getLogs']
    a.insist(len(pulls)==1,'Transfer capture missing')
    q=pulls[0][0]['params'][0]
    a.insist(int(q["fromBlock"],16)==lo and int(q["toBlock"],16)==lo+3000 and q["address"].lower()==a.USDC.lower() and q["topics"][2].lower().endswith(a.BRIDGE[2:]),'Wrong transfer filter')
    logs=pulls[0][1]['result']
    a.insist(len(windows["attempted"])==min(25,len(logs)),'Sampling mismatch')
    links=[]
    for idx,(ev,lg) in enumerate(zip(windows['attempted'],logs)):
        req,reply=bodies[ev['ledger_reply']]
        sender='0x'+lg['topics'][1][-40:]
        amt=int(lg['data'],16)/1e6
        block=int(lg['blockNumber'],16)
        stamp=hashes[block]
        a.insist(ev["block"]==block and lg["transactionHash"]==ev["tx_hash"] and lg["logIndex"]==ev["log_index"],'Wrong transfer link')
        a.insist(req['type']=='userNonFundingLedgerUpdates' and req["user"]==sender and req['startTime']==(stamp-1200)*1000 and req["endTime"]==(stamp+7200)*1000,'Ledger request mismatch')
        eligible=[]
        for j,r in enumerate(reply):
            d=r.get('delta',{})
            if d.get('type')=='deposit' and abs(float(d.get('usdc',0))-amt)<.01 and r['time']/1000-stamp>=-60:
                eligible.append((abs(r["time"]/1000-stamp),j))
        best=min(eligible)[1] if eligible else None
        links.append(dict(log_index_within_response=idx,ledger_reply=ev['ledger_reply'],eligible_records=len(eligible),
                          candidate_row=best,credit_hash=reply[best].get('hash') if best is not None else None))
    c=Counter(row['credit_hash'] for row in links if row['credit_hash'])
    return dict(sample=windows['sample'],source_check_only=True,attempts=len(links),matched=sum(r['candidate_row'] is not None for r in links),
                ambiguous=sum(r['eligible_records']>1 for r in links),repeated_credit_ids=sum(n-1 for n in c.values() if n>1),records=links)
if __name__=='__main__':
    print(json.dumps(inspect(Path(sys.argv[1])),indent=2,sort_keys=True))
