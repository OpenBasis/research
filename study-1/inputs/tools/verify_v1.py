"""Read the pinned V1 tree and check its contents. No checkout or execution of study code."""
from hashlib import sha256
from pathlib import Path
import argparse, datetime as dt, json, os, subprocess, sys
V1 = '70333fc13fcd1d69bfc46d1389eb7eb75830619a'
V1_R3 = 'b93a2b353882099a89a9a00fd73a32c76c3da424'
DESIGN = '8e5010524e7b34c0c89bfe758067ef92db6ee52db682f23eae87ef09bd657e32'
TREE = '183f0e59982f1611ff3282ef4ed3610c46548d7e'
def require(ok, msg):
    if not ok:
        raise ValueError(msg)
def verify(repo, git):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1')
    def g(*args):
        return subprocess.check_output([git, '--no-optional-locks','-C',str(repo), *args], env=env)
    require(g('rev-parse',V1+'^{tree}').decode().strip()==TREE,'V1 tree')
    require(g('rev-parse',V1+'^').decode().strip()==V1_R3,'round 3 parent')
    changes=g('diff','--name-only',V1_R3,V1,'--',':!audit/**').decode().splitlines()
    require(set(changes)=={'study/CHANGELOG.md','study/scripts/run_all.py','reports/tables/route_latency.json','data/MANIFEST.json'},'unexpected change after R3')
    seals=g('log','--format=%H','--reverse',V1,'--','DESIGN.md').decode().splitlines()
    require(len(seals)==8,'seal count')
    for s in seals:
        require(g('diff-tree','--root','--no-commit-id','--name-only','-r',s).decode().splitlines()==['DESIGN.md'],s)
    files={}
    for line in g('ls-tree','-r',V1).decode().splitlines():
        info,name=line.split('\t',1)
        mode,typ,oid=info.split()
        require(typ=='blob' and mode in ('100644','100755'),name)
        p=repo/name
        require(not p.is_symlink() and p.resolve().is_relative_to(repo.resolve()),name)
        content=p.read_bytes()
        from hashlib import sha1
        require(sha1(b'blob '+str(len(content)).encode()+b'\0'+content).hexdigest()==oid,name+' differs from V1 Git blob')
        files[name]=sha256(content).hexdigest()
    require(files['DESIGN.md']==DESIGN,'Study 0 cross-reference')
    counts={}
    for what,val in json.loads((repo/'data/MANIFEST.json').read_text())['scopes'].items():
        require(len(val['files'])==val['n_files'],what)
        for k,h in val['files'].items():
            require(files.get(k)==h,k)
        counts[what]=val['n_files']
    require(sum(counts.values())==99,'V1 manifest incomplete')
    audits={}
    for n in (1,2,3):
        data=json.loads((repo/f'audit/AUDIT_MANIFEST_round{n}.json').read_text())
        for k,h in data['files'].items():
            require(files.get('audit/'+k)==h,k)
        audits[n]={'target':data['audited_commit'],'entries':len(data['files']),'verdict_sha256':files[f'audit/verdict_round{n}.md']}
    require(audits[3]['target']==V1_R3,'R3 target')
    return {'verified_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
            'scope':'V1 inherited bytes and Git lineage only. No engine execution or Study 1 verdict.',
            'tree':TREE,'snapshot':V1,'unchanged_blobs':len(files),'seals':seals,'post_pass_non_audit_changes':changes,
            'v1_checks':counts,'audit_manifest_checks':audits,
            'sha256':{k:files[k] for k in ['DESIGN.md','frozen_rules/rules.json','data/registry.yaml','study/POLICY_PROVENANCE.md','study/engine/core.py','study/engine/panel.py','study/scripts/run_all.py','requirements.lock','data/MANIFEST.json']}}
if __name__ == '__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('repo',type=Path)
    a.add_argument('--git',default='git')
    p=a.parse_args()
    print(json.dumps(verify(p.repo,p.git),indent=2))
