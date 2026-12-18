"""Study 1 offline build. Work directories must be new. Source material is read-only."""
from pathlib import Path
import sys, json, os, shutil, hashlib, subprocess, datetime as dt, csv, re
ROOT=Path(__file__).resolve().parents[1]
I=ROOT/'inputs'
E=I/'evidence'
C=I/'control'
def read(p):return json.loads(Path(p).read_bytes())
def sha(f): return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def save(f,x):
    f.parent.mkdir(exist_ok=True,parents=True)
    f.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+'\n')
def copy(a,b):
    b.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(a,b)
def files(p):
    return sorted(f for f in p.rglob('*') if f.is_file() and f.name!='.DS_Store' and not any(k in ('__pycache__','.pytest_cache') for k in f.parts))
def tree(a,b):
    for f in files(a):copy(f,b/f.relative_to(a))
def verify():
    idx=I/'inputs.json'
    if sha(idx)!='253f9bc4b85b69d986c71e76b721779cf0c9c1dc7a6e68f81e5664fa68532038' or sha(ROOT/'DESIGN.md')!='e9540bd40d756470cc771a48867a9448c02b259af103a275360dbe3ac52e1bc5':
        raise ValueError('Study design or inventory hash mismatch')
    for f,h in read(idx).items():
        if sha(I/f)!=h: raise ValueError('Changed input '+f)
    if {str(f.relative_to(I)) for f in files(I)} != set(read(idx))|{'inputs.json'}:raise ValueError('Unexpected files inside inputs')
    if not __debug__:raise ValueError('Python optimization must be off')
    print('Design and all 659 input hashes checked',flush=True)
def run(w,base,*args):
    print(w.name,base.name,*[str(x).replace(str(w),'<work>') for x in args],flush=True)
    env=dict(os.environ,TZ="UTC",PYTHONHASHSEED="0",PYTHONDONTWRITEBYTECODE="1",
             SOURCE_DATE_EPOCH="0",MPLBACKEND="Agg",MPLCONFIGDIR=str(w/'cache'/'mpl'),
             NUMBA_CACHE_DIR=str(w/'cache'/'numba'),STUDY_NO_NUMBA="0",
             OMP_NUM_THREADS="1",VECLIB_MAXIMUM_THREADS="1",OPENBLAS_NUM_THREADS="1",
             NUMBA_NUM_THREADS="1",MKL_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    env.pop('PYTHONPATH',None)
    subprocess.run([sys.executable,'-B','-u',*map(str,args)],env=env,cwd=base,check=True)
def common(x):
    for k in ['requirements.lock','requirements.in','DESIGN.md','Makefile','frozen_rules/rules.json']:
        copy(C/k,x/k)
    tree(C/'study',x/'study')
    (x/'reports/tables').mkdir(parents=True)
    (x/'reports/figures').mkdir()
def engine(w,x,archive=False):
    b=x/'study'
    run(w,b,'-m','engine.panel')
    idx=read(x/'data/processed/index.json')
    assert idx['T_hours']==(28383 if archive else 30504)
    run(w,b,'scripts/run_all.py')
    if archive:
        run(w,b,'scripts/make_report.py')
        run(w,b,'scripts/make_manifest.py')
    run(w,b,'-m','pytest','tests','-q','--disable-warnings','-p','no:cacheprovider')
def original(w):
    x=w/'control'
    common(x)
    copy(C/'data/registry.yaml',x/'data/registry.yaml')
    tree(C/'data/raw',x/'data/raw')
    engine(w,x,True)
    def flatten(p):
        return {k:v for r in read(p/'data/MANIFEST.json')['scopes'].values() for k,v in r['files'].items()}
    old,new=flatten(C),flatten(x)
    diff={k:[old.get(k),new.get(k)] for k in sorted(old.keys()|new.keys()) if old.get(k)!=new.get(k)}
    print('Control',len(old),'files, mismatches',list(diff),flush=True)
    save(w/'results/validation/control.json',dict(original_files=len(old),rebuilt_files=len(new),mismatches=diff,nav_equal=sha(x/'reports/tables/nav_series_2m.npy')==sha(C/'reports/tables/nav_series_2m.npy'),manifest_identical=sha(x/'data/MANIFEST.json')==sha(C/'data/MANIFEST.json')))
    if any(k.startswith(('reports/tables','data/processed','study/','frozen_rules/rules.json')) for k in diff):raise ValueError('Resolve numerical or code differences before continuing')

def updated(w):
    if not read(w/'results/validation/control.json')['nav_equal']:
        raise ValueError('Control does not reproduce the archived trajectory')
    x=w/'updated'
    common(x)
    copy(I/'registry/registry.yaml',x/'data/registry.yaml')
    raw=x/'data/raw'
    for k in ['hourly','support','documents','route']:
        tree(E/k/'normalized',raw)
    for f in (E/'documents').glob('D11*html'):copy(f,raw/'hl_docs'/f.name)
    copy(I/'registry/census.json',raw/'census/census.json')
    b=raw/'bridge'
    copy(C/'data/raw/bridge/bridge_contract_deployment.json',b/'bridge_contract_deployment.json')
    prev=read(C/'data/raw/bridge/deposit_credit_lineage_v2.json')
    gaps=read(C/'data/raw/bridge/block_gap_samples.json')
    joins=read(I/'registry/october_joins.json')
    for s in joins['samples']:
        s['credit_latency_s']=(s['hl_credit_time_ms']-s['onchain_ts']*1000)/1000
        prev['samples'].append(s)
    ts=joins['block_stamps']
    gaps['windows'].append(dict(window='2026-10-15',first_block=joins['first_block'],consecutive_gaps_s=[j-i for i,j in zip(ts,ts[1:])]))
    assert len(prev['samples'])==182 and len(gaps['windows'])==15
    save(b/'block_gap_samples.json',gaps)
    save(b/'deposit_credit_lineage_v2.json',prev)
    save(w/'results/validation/derived.json',{str(k.relative_to(raw)):sha(k) for k in files(raw)})
    # The V1 route renderer has literal counts, dates and conclusions. Only replace
    # descriptive metadata in the generated refreshed run. Keep arithmetic intact.
    driver=x/'study/scripts/run_all.py'
    s=driver.read_text()
    s=s.replace('176 credit samples','182 credit samples').replace('176 samples','182 samples')
    i=s.index('        "normal_path_hourly_bucket_conclusion":')
    j=s.index('    IO.save_json("route_latency.json"',i)
    s=s[:i]+'''        "normal_path_hourly_bucket_conclusion":
            "Same-hour normal landing is a model assumption. See independent timing checks.",
        "bridge_first_activity_evidence": deploy,
        "lineage_coverage_note":
            "176 historical matches retained from V1 and six October 2026 matches. "
            "The historical first-transfer evidence applies only to the sampled contract. "
            "Earlier service and unsuccessful attempts cannot be inferred.",
    }
'''+s[j:]
    driver.write_text(s)
    save(w/'results/validation/driver.json',dict(original=sha(C/'study/scripts/run_all.py'),refreshed=sha(driver),core=sha(x/'study/engine/core.py'),rules=sha(x/'frozen_rules/rules.json')))
    engine(w,x)
    tree(x/'reports/tables',w/'results/tables')
    copy(x/'data/processed/index.json',w/'results/validation/panel.json')
    copy(x/'data/registry.yaml',w/'results/method/registry.yaml')
    copy(x/'frozen_rules/rules.json',w/'results/method/rules.json')
    copy(driver,w/'results/method/run_all.py')
    for kind in ['block_gap_samples.json','deposit_credit_lineage_v2.json']:
        copy(b/kind,w/'results/validation/route'/kind)

def sum_files(p):
    return {f.relative_to(p).as_posix():sha(f) for f in files(p)}
def main():
    import argparse, importlib.metadata as md, platform
    parser=argparse.ArgumentParser(description='Offline reproduction. Provide a new directory outside the study.')
    parser.add_argument('destination',type=Path)
    parser.add_argument('--stage',choices=['all','core','complete'],default='all')
    parser.add_argument('--compare',action='store_true',help='check every built result against the submission')
    a=parser.parse_args()
    w=a.destination.resolve()
    if w==ROOT or ROOT in w.parents:raise ValueError('Use a new sibling location outside the repository')
    verify()
    if sys.version_info[:3]!=(3,13,15):raise RuntimeError('Pinned interpreter is CPython 3.13.15')
    for line in (C/'requirements.lock').read_text().splitlines():
        name,version=line.split('==')
        if md.version(name)!=version: raise ValueError('Package differs: '+name)
    if a.stage!='complete':
        w.mkdir(mode=0o700,parents=True,exist_ok=False)
        save(w/'environment.json',dict(python=sys.version.split()[0],platform=platform.system(),machine=platform.machine(),
                  interpreter_sha256=sha(sys.executable),lock=sha(C/'requirements.lock')))
        run(w,I,'-m','unittest','discover','-s','tools','-q')
        original(w)
        updated(w)
        run(w,ROOT/'code','diagnostics.py',w)
        run(w,ROOT/'code','figures.py',w)
        save(w/'base.json',dict(sources={z:sha(ROOT/'code'/z) for z in ('build.py','figures.py','diagnostics.py')},
              products=sum_files(w/'results'),ctrl=sum_files(w/'control'),refresh=sum_files(w/'updated')))
    if a.stage=='core':
        print('Core complete. Run --stage complete on this same work directory to finish.',flush=True)
        return
    base=read(w/'base.json')
    assert all(sha(ROOT/'code'/k)==s for k,s in base['sources'].items())
    assert base['products']==sum_files(w/'results') and base['ctrl']==sum_files(w/'control') and base['refresh']==sum_files(w/'updated')
    for k in ['control','updated']:
        run(w,ROOT/'code','checks/supplementary.py',w/k,w/'results'/'checks'/k)
    # These read-only diagnostics run against the same panel and traces.
    run(w,ROOT/'code','checks/exposure.py',w)
    run(w,ROOT/'code','checks/sources.py',w)
    run(w,ROOT/'code','render.py',w)
    run(w,ROOT/'code','checks/revision.py',w)
    end=sum_files(w/'results')
    save(w/'result_hashes.json',end)
    if a.compare:
        target=read(ROOT/'result_hashes.json')
        diff=sorted(k for k in end.keys()|target.keys() if target.get(k)!=end.get(k))
        if diff:raise ValueError('Differences against reference files: '+str(diff))
        if target!=sum_files(ROOT/'results'):raise ValueError('Reference result files changed')
    print(len(end),'deterministic products hashed',flush=True)
if __name__=='__main__':main()
