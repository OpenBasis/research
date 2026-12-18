#!/usr/bin/env python3
"""OpenBasis Study 1. Capture source evidence in a new directory without running strategy code."""
import os,sys,hashlib,json
from pathlib import Path
import capture_hourly as hourly
import capture_support as support

def manifest(root,status):
    files={}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            files[p.relative_to(root).as_posix()]=dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size)
    support.write_json(root/"INVENTORY.json",dict(files=files,status=status,study_sealed=False))

def collect(parent):
    os.umask(0o077)
    root=hourly.new_destination(parent)
    status={"hourly":"not_started","support":"not_started"}
    try:
        code=hourly.capture(root/"hourly")
        status["hourly"]=["complete","review_gaps","blocked"][code]
        if code==2:
            return 2
        status["support"]="incomplete"
        support.collect(support.prepare(root/"support"))
        status["support"]="captured_pending_review"
        print("Evidence saved. Review gaps, D10, the outage census and source changes before sealing.")
        return code
    except Exception as exc:
        status["error"]=str(exc)
        print(f"Incomplete source capture. {exc}",file=sys.stderr)
        return 2
    finally:
        manifest(root,status)

if __name__=="__main__":
    if len(sys.argv)!=2:
        sys.exit("Usage: python3 -B collect.py NEW_OUTPUT_DIRECTORY")
    try:
        raise SystemExit(collect(sys.argv[1]))
    except (ValueError,OSError) as exc:
        print(str(exc),file=sys.stderr)
        raise SystemExit(2)
