"""Rebuild in a fresh private directory or compare the existing immutable calculation and reporting stages."""
import argparse,hashlib,json,os,subprocess,sys,shutil
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent

def now():
    return datetime.now(timezone.utc).isoformat()
def load(path):
    return json.loads(path.read_text())
def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def must(ok,what):
    if not ok:
        raise ValueError(what)

def inventory(cold,read,check,summary):
    results={}
    must(load(cold/'execution.json').get('success') is True,'simulation status')
    for group,base,files in [('capture',cold/'evidence',load(cold/'manifest.json')),
                           ('measure',read/'tables',None),('check',check,None),
                           ('summary',summary,load(summary/'manifest.json'))]:
        names={p.relative_to(base).as_posix():digest(p) for p in base.rglob('*') if p.is_file()}
        if files is not None:
            must(files=={k:v for k,v in names.items() if k!='manifest.json'},group+' integrity')
        if group=='measure':
            must(set(names)=={'historical.json','joint.json','measurements.jsonl'},'measurement files')
        if group=='check':
            must(set(names)=={'protocol.jsonl','tickets.csv','check.json'},'cross-check files')
        results.update({group+'/'+k:v for k,v in names.items()})
    src=load(summary/'decision.json')
    must(src['rows']==load(check/'check.json')['rows'],'case totals')
    must(src['checksums']['measures']==results['measure/measurements.jsonl'],'measurement hash')
    must(src['checksums']['capture']==digest(cold/'manifest.json'),'capture hash')
    must(load(check/'check.json')['tickets']==results['check/tickets.csv'],'ticket hash')
    must(load(check/'check.json')['checks']==results['check/protocol.jsonl'],'checks hash')
    return results

def rebuild(stage,out):
    out.mkdir(mode=0o700,exist_ok=False)
    cold,read,check,summary=[out/k for k in ('cold','read','check','summary')]
    # The isolated interpreter imports only the current verified code directory and its locked packages.
    tasks=[('build',[stage,cold,'candidate']),('measure',[cold,read]),('crosscheck',[cold,check]),
           ('summarize',[cold,read,summary])]
    with (out/'commands.jsonl').open('x') as commands:
        for name,args in tasks:
            cmd=[sys.executable,'-I','-B','-u','-c',
                f'import os,sys,runpy;sys.path.insert(0,os.getcwd());runpy.run_module("{name}",run_name="__main__")',
                *map(str,args)]
            started=now()
            print(started,name,flush=True)
            with (out/(name+'.log')).open('x') as f:
                proc=subprocess.run(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
            print(json.dumps(dict(command=cmd,started=started,ended=now(),exit=proc.returncode)),file=commands,flush=True)
            proc.check_returncode()
    return inventory(cold,read,check,summary)

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument('output',type=Path)
    how=p.add_mutually_exclusive_group(required=True)
    how.add_argument('--stage',type=Path,help='private verified Stage A attempt directory')
    how.add_argument('--existing',nargs=4,type=Path,metavar=('COLD','READ','CHECK','SUMMARY'))
    p.add_argument('--compare',type=Path)
    a=p.parse_args()
    out=a.output.resolve()
    must(not out.exists(),'new directory required')
    if a.stage:
        actual=rebuild(a.stage.resolve(strict=True),out)
    else:
        out.mkdir(mode=0o700)
        actual=inventory(*a.existing)
    dest=out/'products.json'
    dest.write_text(json.dumps(actual,indent=2,sort_keys=True)+'\n')
    must(load(dest)==actual,'readback')
    if a.compare:
        other=load(a.compare)
        mismatch={k:[actual.get(k),other.get(k)] for k in set(actual)|set(other) if actual.get(k)!=other.get(k)}
        must(not mismatch,dict(count=len(mismatch),examples=list(mismatch.items())[:10]))
    print(now(),len(actual),digest(dest),'compared' if a.compare else 'inventoried')
if __name__=='__main__':
    main()
