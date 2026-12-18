"""Independent recovery for D10 and venue metadata when the Treasury feed stalls."""
from pathlib import Path
import os,sys
import capture_support as base

def run(out):
    rec=base.Capture(out)
    meta=rec.json("D11",base.HL,{"type":"meta"})
    base.insist(set(base.ASSETS).issubset({a["name"] for a in meta["universe"]}),"Missing asset metadata")
    base.write_json(out/"normalized/hyperliquid/meta.json",meta)
    info=base.route(rec)
    base.write_json(out/"D10-candidate.json",info)
    base.insist(info["attempted"],"No transfer attempts observed. Review RPC evidence.")
    print("Transfer records and credit sources captured, pending review.")

if __name__=="__main__":
    os.umask(0o077)
    run(base.prepare(sys.argv[1]))
