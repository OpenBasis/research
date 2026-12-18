#!/usr/bin/env python3
"""Read public Study 1 evidence outside the trading engine. Python 3.10+ standard library."""
from datetime import datetime, timezone
from pathlib import Path
import csv, io, hashlib, json, math, sys, time, urllib.error, urllib.request

UTC = timezone.utc
DAYS = 86400
CUTOFF = int(datetime(2026, 12, 14, 23, tzinfo=UTC).timestamp())
FIRST = int(datetime(2023, 6, 23, tzinfo=UTC).timestamp())
HL = "https://api.hyperliquid.xyz/info"
RPC = "https://arb1.arbitrum.io/rpc"
CDN = "https://d2v1fiwobg9w6.cloudfront.net/"
LLAMA = "https://yields.llama.fi/chart/"
POOLS = {
    "aave_v3_arbitrum_usdc_native": "d9fa8e14-0447-4207-9ae8-7810199dfa1f",
    "aave_v3_arbitrum_usdce": "7aab7b0f-01c1-4467-bc0d-77826d870f19",
    "lido_steth": "747c1d2a-c668-4682-b9f9-296708a3dd90",
    "ethena_susde": "66985a81-9c51-46ca-9977-42b4fe7bc6df",
    "sky_sdai": "c8a24fee-ec00-4f38-86c0-9f6daebc4225",
}
ASSETS = ("ETH","BTC")
SAMPLE = int(datetime(2026,10,15,tzinfo=UTC).timestamp())
USDC = "0xaf88d065e77c8cC2239327C5EDb3A432268e5831"
BRIDGE = "0x2df1c51e09aecf9cacb7bc98cb1742757f163df7"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ENC = dict(sort_keys=True,separators=(',',':'),allow_nan=False)

def insist(ok, message):
    if not ok:
        raise ValueError(message)

def epoch(s):
    t = datetime.fromisoformat(s.replace("Z","+00:00"))
    insist(t.tzinfo is not None, "Timestamp needs a UTC offset")
    return t.timestamp()

def iso(t):
    return datetime.fromtimestamp(t,UTC).isoformat().replace("+00:00","Z")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as f:
        f.write(data)

def write_json(path, obj):
    save(path,(json.dumps(obj,**ENC)+"\n").encode())

def number(x):
    insist(not isinstance(x,bool) and math.isfinite(float(x)), "Value is not a finite number")

def prepare(path):
    out = Path(path).expanduser().resolve()
    for p in (out,*out.parents):
        insist(p.name.lower()!="baseline original" and not (p/"frozen_rules"/"rules.json").is_file(), "Use a fresh destination outside baseline archives")
    insist(out!=Path(__file__).parent.resolve() and Path(__file__).parent.resolve() not in out.parents,"Choose a destination outside the tool directory")
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    return out

class Capture:
    def __init__(self, base):
        self.base = base
        self.count = 0

    def request(self, tag, url, payload=None):
        body = json.dumps(payload,**ENC).encode() if payload is not None else None
        headers = {"User-Agent":"OpenBasis-Study1-source-check/1.0","Accept-Encoding":"identity"}
        if body is not None:
            headers["Content-Type"]="application/json"
        for attempt in range(1,4):
            self.count += 1
            rel = f"replies/{tag}/{self.count:05d}.bin"
            meta = dict(tag=tag,url=url,method="POST" if body else "GET",
                        body=body.decode() if body else None,attempt=attempt,
                        started=iso(time.time()),headers=headers)
            data = None
            try:
                req = urllib.request.Request(url, data=body,headers=headers)
                with urllib.request.urlopen(req,timeout=80) as r:
                    meta.update(code=r.status,actual_url=r.geturl())
                    data = r.read()
            except urllib.error.HTTPError as e:
                meta.update(code=e.code,error=str(e))
                data = e.read()
            except (OSError,TimeoutError) as e:
                meta["error"]=str(e)
            meta["retrieved_utc"]=iso(time.time())
            if data is not None:
                save(self.base/rel,data)
                meta.update(file=rel,bytes=len(data),sha256=digest(data))
            with (self.base/"requests.jsonl").open("a",encoding="utf-8") as f:
                print(json.dumps(meta,**ENC),file=f)
            if meta.get("code")==200 and data:
                time.sleep(0.20)
                return data
            if meta.get("code",500) not in (408,429,500,502,503,504) or attempt==3:
                raise RuntimeError(f"{tag}: {meta.get('error','empty or invalid response')}")
            time.sleep(2**attempt)

    def json(self,tag,url,payload=None):
        return json.loads(self.request(tag,url,payload))

def index(rows,key):
    by_key={}
    duplicates=0
    for row in rows:
        t=key(row)
        if t in by_key:
            insist(by_key[t]==row,"Conflicting observations at "+str(t))
            duplicates+=1
        by_key[t]=row
    insist(by_key,"Empty series")
    return [by_key[t] for t in sorted(by_key)],duplicates

def span(rows, key, dup):
    return dict(observations=len(rows),first=iso(key(rows[0])),last=iso(key(rows[-1])),
                duplicates=dup)

def rates(name,source):
    rows,dup=index((r for r in source["data"] if epoch(r["timestamp"])<CUTOFF),
                   lambda r:epoch(r["timestamp"]))
    valid=[r for r in rows if r.get("apy") is not None]
    insist(valid,"No generic apy observations")
    for r in valid:
        number(r["apy"])
    t0=epoch(valid[0]["timestamp"])
    if name in ("lido_steth","aave_v3_arbitrum_usdce"):
        insist(t0<FIRST,"Missing required opening observation")
    details=span(rows,lambda r:epoch(r["timestamp"]),dup)
    details.update(null_apy=len(rows)-len(valid),
                   first_eligible_label=iso((int(t0)//3600+1)*3600),
                   last_eligible_observation=valid[-1]["timestamp"],
                   available_fields=sorted(set().union(*(r.keys() for r in valid))))
    return {"data":rows},details

def stats_day(s):
    # The V1 stats CDN dates are UTC midnight without an offset. Only this
    # documented source may omit it. Reject all non-midnight observations.
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    if d.tzinfo is None:
        d=d.replace(tzinfo=UTC)
    insist(d.timestamp()%DAYS==0, "Daily timestamp is not UTC midnight")
    return d.timestamp()

def market_days(name,obj):
    data=obj["chart_data"]
    output,coverage={},{}
    for a in ASSETS:
        rows=data[a] if name=="liquidity_by_coin" else [r for r in data if r.get("coin")==a]
        rows,dup=index((r for r in rows if stats_day(r["time"])<=CUTOFF-DAYS),lambda r:stats_day(r["time"]))
        for row in rows:
            number(row["mid_price" if name=="liquidity_by_coin" else "open_interest"])
            if name=="liquidity_by_coin":
                insist(any(row.get("median_slippage_"+s) is not None for s in ["0","1000","3000","10000","30000","100000"]),"No usable depth node")
        insist(stats_day(rows[0]["time"])<=FIRST-DAYS,"Missing opening lagged observation")
        output[a]=rows
        coverage[a]=span(rows,lambda r:stats_day(r["time"]),dup)
    if name=="open_interest":
        output=output["ETH"]+output["BTC"]
    else:
        insist([stats_day(x["time"]) for x in output["ETH"]]==[stats_day(x["time"]) for x in output["BTC"]],"Nonidentical depth date grids")
    return {"chart_data":output},coverage

def treasury(data):
    rows=csv.reader(io.StringIO(data.decode("utf-8-sig")))
    head=next(rows)
    insist(len(head)==2 and head[1]=="DTB3","Unexpected FRED columns")
    dated=[]
    for row in rows:
        if not row:
            continue
        insist(len(row)==2,"Invalid FRED record")
        d=datetime.strptime(row[0],"%Y-%m-%d").replace(tzinfo=UTC).timestamp()
        if d<=CUTOFF-DAYS:
            if row[1] not in ("","."):
                number(row[1])
            dated.append(row)
    dated,dup=index(dated,lambda r:r[0])
    valid=[r for r in dated if r[1] not in ("",".")]
    insist(valid and valid[0][0]<"2023-06-23","No opening T-bill observation")
    buf=io.StringIO()
    csv.writer(buf,lineterminator="\n").writerows([head,*dated])
    return buf.getvalue().encode(),dict(first=valid[0][0],last=valid[-1][0],duplicates=dup,rows=len(dated))

def candles(rec,coin):
    rows=[]
    for start in range(CUTOFF-5400*3600,CUTOFF,480*3600):
        end=min(start+480*3600,CUTOFF)
        body=dict(type="candleSnapshot",req=dict(coin=coin,interval="1h",startTime=start*1000,endTime=end*1000-1))
        page=rec.json("D3",HL,body)
        insist(isinstance(page,list),"Malformed candle page")
        for r in page:
            insist(r["s"]==coin and r["i"]=="1h" and r["t"]%3600000==0,"Candle key mismatch")
            number(r["c"])
            if start*1000<=r["t"]<end*1000 and r["T"]<CUTOFF*1000:
                rows.append(r)
    rows,dup=index(rows,lambda r:r["t"])
    return rows,span(rows,lambda r:r["t"]/1000,dup)

def route(rec):
    """A predetermined window. Archive raw evidence only. No timing statistics."""
    def rpc(method,params):
        doc=rec.json("D10",RPC,dict(jsonrpc="2.0",id=1,method=method,params=params))
        if doc.get("error") or doc.get("result") is None:
            raise ValueError(f"{method} returned an error or null")
        return doc["result"]
    cache={}
    def block(n):
        if n not in cache:
            obj=rpc("eth_getBlockByNumber",[hex(n),False])
            insist(int(obj["number"],16)==n,"Block mismatch")
            cache[n]=int(obj["timestamp"],16)
        return cache[n]
    lo,hi=100000000,int(rpc("eth_blockNumber",[]),16)
    insist(block(lo)<=SAMPLE<block(hi),"Unbracketed date")
    while hi-lo>1:
        mid=(lo+hi)//2
        if block(mid)<=SAMPLE:
            lo=mid
        else:
            hi=mid
    insist(block(lo)<=SAMPLE<block(lo+1),"Incorrect sample start")
    topic="0x"+"0"*24+BRIDGE[2:]
    logs=rpc("eth_getLogs",[{"fromBlock":hex(lo),"toBlock":hex(lo+3000),"address":USDC,"topics":[TRANSFER,None,topic]}])
    insist(isinstance(logs,list),"Invalid transfer list")
    stamps=[block(k) for k in range(lo,lo+61)]
    records=[]
    seen=set()
    for lg in logs[:25]:
        n=int(lg["blockNumber"],16)
        key=lg["transactionHash"],lg["logIndex"]
        insist(not lg.get("removed") and lo<=n<=lo+3000 and key not in seen and lg["address"].lower()==USDC.lower() and lg["topics"][0].lower()==TRANSFER and lg["topics"][2].lower()==topic,"Conflicting transfer metadata")
        seen.add(key)
        address="0x"+lg["topics"][1][-40:]
        insist(len(address)==42 and int(address,16)>=0,"Malformed sender")
        stamp=block(n)
        request=dict(type="userNonFundingLedgerUpdates",user=address,startTime=(stamp-1200)*1000,endTime=(stamp+7200)*1000)
        updates=rec.json("D10",HL,request)
        insist(isinstance(updates,list),"Malformed public credit evidence")
        records.append(dict(tx_hash=key[0],log_index=key[1],block=n,block_time=stamp,ledger_reply=rec.count,records=len(updates)))
    return dict(sample=iso(SAMPLE),first_block=lo,block_timestamps=stamps,logs_in_window=len(logs),attempted=records,
                note="Raw source inventory only. Transfer-to-credit matching and quantiles remain uncomputed.")

def collect(out):
    rec=Capture(out)
    info={}
    root=out/"normalized"
    for coin in ASSETS:
        rows,info["D3 "+coin]=candles(rec,coin)
        write_json(root/f"hyperliquid/candles1h_{coin}.json",rows)
    for code,name in [("D4","liquidity_by_coin"),("D5","open_interest")]:
        obj,info[code]=market_days(name,rec.json(code,CDN+name))
        write_json(root/f"hl_stats/{name}.json",obj)
    for name,pool in POOLS.items():
        code="D6" if name.startswith("aave") else ("D7" if name=="lido_steth" else "D9")
        obj,info[code+" "+name]=rates(name,rec.json(code,LLAMA+pool))
        write_json(root/f"defillama/{name}.json",obj)
    flat,info["D8"]=treasury(rec.request("D8","https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTB3"))
    save(root/"fred/DTB3.csv",flat)
    meta=rec.json("D11",HL,dict(type="meta"))
    insist(set(ASSETS).issubset({a["name"] for a in meta["universe"]}),"Missing asset metadata")
    write_json(root/"hyperliquid/meta.json",meta)
    info["D11"]={"meta":"snapshot","documents":[]}
    for topic in ["fees","margining","funding","liquidations"]:
        raw=rec.request("D11","https://hyperliquid.gitbook.io/hyperliquid-docs/trading/"+topic)
        insist(topic.encode() in raw.lower(), "Check venue documentation response")
        save(root/f"hl_docs/{topic}.html",raw)
        info["D11"]["documents"].append(topic)
    write_json(out/"support-coverage.json",info)
    d10=route(rec)
    write_json(out/"D10-candidate.json",d10)
    insist(d10["attempted"],"No transfer attempts observed. Review RPC evidence.")
    write_json(out/"manual-review.json",{"status":"UNSEALED","required":["D10 matching, prior-date lineage, failures, reused and ambiguous data","F8 incident census and date-specific evidence","Source roll-forward, revisions, field definitions, availability, stale coverage","Design review, environment verification and authorized seal"]})

if __name__=="__main__":
    if len(sys.argv)!=2:
        sys.exit("Usage: python3 capture_support.py NEW_OUTPUT_DIRECTORY")
    collect(prepare(sys.argv[1]))
