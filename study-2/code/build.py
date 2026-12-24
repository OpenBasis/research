"""Offline entry point. Input is the completed, verified Stage A directory."""
from pathlib import Path
from datetime import datetime, timezone
from importlib.metadata import version
import sys, hashlib, json, os, platform, csv, subprocess, shutil, time, traceback

HERE = Path(__file__).resolve().parent
PINS = HERE/'reference'
SEAL = 'e2c3ceedb17701c8df11c814b2a1573675660a400e29673894fc52bb43c5ad11'
PROCESSED = 'f5ff8d0c46328655c70fed7527d15466d8d7560c25c95f906091c56da0dbe445'
def now():
    return datetime.now(timezone.utc).isoformat()
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def dump(file,obj):
    file.write_text(json.dumps(obj,sort_keys=True,indent=2,allow_nan=False,default=lambda x:x.item())+'\n')
def verify(test,what):
    if not test:
        raise RuntimeError(what)
def configure(work):
    os.umask(0o077)
    for k in 'NUMBA_NUM_THREADS MKL_NUM_THREADS VECLIB_MAXIMUM_THREADS OPENBLAS_NUM_THREADS NUMEXPR_NUM_THREADS OMP_NUM_THREADS'.split():
        os.environ[k]='1'
    os.environ.update(TZ='UTC',MPLBACKEND='Agg',MPLCONFIGDIR=str(work/'plot'),NUMBA_CACHE_DIR=str(work/'jit'),
                      XDG_CACHE_HOME=str(work/'cache'),STUDY_NO_NUMBA='0',NUMBA_DISABLE_JIT='0')
    time.tzset()
    pin=json.loads((PINS/'environment.json').read_text())
    verify(sys.flags.optimize==0 and sys.flags.isolated and sys.dont_write_bytecode,'use -I -B without -O')
    verify(platform.system()=='Darwin' and platform.machine()==pin['architecture'] and sys.version==pin['python'],'platform')
    verify(digest(Path(sys.executable))==pin['binary_sha256'] and digest(PINS/'requirements.lock')==pin['lock_sha256'],'runtime')
    verify({k:version(k) for k in pin['versions']}==pin['versions'],'lock')
    verify(digest(HERE/'DESIGN.md')==SEAL,'design')
    for line in (PINS/'SHA256SUMS').read_text().splitlines():
        h,f=line.split('  ',1)
        verify(digest(PINS/f)==h,f)
    return pin

def isolate(stage,work):
    # No imports from the original tree. Copy only files explicitly inventoried.
    for line in (stage/'SHA256SUMS').read_text().splitlines():
        h,f=line.split('  ',1)
        verify(digest(stage/f)==h,f)
    with (PINS/'original-register.csv').open() as fh:
        register=list(csv.DictReader(fh))
    verify(len(register)==829,'register')
    for row in register:
        p=stage/'export'/row['original_path']
        verify(p.stat().st_size==int(row['original_bytes']) and digest(p)==row['original_sha256'],str(p))
    v=stage/'replay'
    verify(digest(v/'base.json')==PROCESSED,'Stage A derived inventory')
    base=json.loads((v/'base.json').read_text())
    results=json.loads((PINS/'result_hashes.json').read_text())
    verify(len(results)==76 and len(base['refresh'])==88,'coverage')
    for part,entries in [('updated',base['refresh']),('results',results)]:
        for name,h in entries.items():
            src=v/part/name
            dst=work/part/name
            verify(not src.is_symlink() and digest(src)==h,name)
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,dst)
            verify(digest(dst)==h,name)
    dump(work/'input-identity.json',dict(stage=PROCESSED,registered=len(register),refreshed=base['refresh'],products=results))
    os.chdir(work/'updated')
    sys.path[:0]=[str(work/'updated/study'),str(HERE)]

def main(stage,work,mode):
    work.mkdir(mode=0o700,parents=False,exist_ok=False)
    receipt=dict(started=now(),command=sys.argv,mode=mode,code={p.name:digest(p) for p in HERE.glob('*.py')})
    dump(work/'execution.json',receipt)
    try:
        receipt['environment']=configure(work)
        isolate(stage,work)
        out=work/'evidence'
        out.mkdir()
        import compose
        compose.generate(work/'operated.py')
        sys.path.insert(0,str(work))
        import experiment
        experiment.execute(mode,work,out)
        dump(work/'manifest.json',{p.relative_to(out).as_posix():digest(p) for p in out.rglob('*') if p.is_file()})
        receipt['success']=True
    except BaseException:
        receipt.update(success=False,trace=traceback.format_exc())
        raise
    finally:
        receipt['finished']=now()
        dump(work/'execution.json',receipt)
        print(receipt['finished'],mode,receipt['success'],flush=True)
if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
