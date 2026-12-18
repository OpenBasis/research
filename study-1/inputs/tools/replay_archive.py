"""Replay the hourly parser on original public-source inputs. No strategy calculations."""
from pathlib import Path
import bisect, json, tempfile, contextlib, io
from unittest.mock import patch
import capture_hourly as h
import capture_support as a

def check(repo):
    saved = {}
    for symbol in a.ASSETS:
        for src,filename in (("D1",f"hyperliquid/funding_{symbol}.json"),("D2",f"coinbase/candles1h_{symbol}USD.json")):
            rows=json.loads((repo/"data"/"raw"/filename).read_bytes())
            saved[(src,symbol)]=([h.label(src,symbol,r)-h.LAG[src] for r in rows],rows)
    def offline(page):
        src=page["source"]
        idx,rows=saved[(src,page["coin"])]
        first=bisect.bisect_left(idx,page["source_start_s"])
        last=bisect.bisect_left(idx,page["source_stop_exclusive_s"])
        data=rows[first:last]
        return 200,None,h.encode(data if src=="D1" else data[::-1])
    receipt={}
    with tempfile.TemporaryDirectory() as td, patch.object(h,"END",h.EXTENSION-3600), patch.object(h,"request",offline),patch.object(h.time,"sleep"),contextlib.redirect_stdout(io.StringIO()):
        dest=Path(td)/"test"
        rc=h.capture(dest)
        info=json.loads((dest/"coverage.json").read_text())
        a.insist(rc==1, "Expected retained dated gaps in the V1 inputs")
        for (src,symbol),(idx,rows) in saved.items():
            name=src+"_"+symbol
            stream=info["streams"][name]
            a.insist(stream["status"]=="review_gaps" and not stream["conflicts"],name)
            parsed=json.loads((dest/stream["normalized"]["file"]).read_bytes())
            expected=[r for r,t in zip(rows,idx) if h.WARM<=t and t+h.LAG[src]<=h.END]
            a.insist(parsed==expected,"Parser did not recover original records in "+name)
            receipt[name]={"matched_rows":len(expected),"warmup_absent_labels":len(stream["segments"]["warmup"]["missing_labels"]),
              "study_absent_labels":len(stream["segments"]["original"]["missing_labels"]),"unchanged":True}
        for entry in (dest/"provenance.jsonl").read_text().splitlines():
            item=json.loads(entry)
            a.insist(a.digest((dest/item["file"]).read_bytes())==item["sha256"],item["file"])
    return {"scope":"Offline replay of simulated API pages made from archived V1 raw inputs. No new responses or PnL calculations.","streams":receipt}
if __name__=="__main__":
    import sys
    print(json.dumps(check(Path(sys.argv[1])),indent=2))
