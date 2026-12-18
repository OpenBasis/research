"""Round 2 release checks. Stop if trading outputs or any original clock series drift."""
from pathlib import Path
import csv
import hashlib
import json
import math
import sys

repo=Path(__file__).resolve().parents[2]
r=Path(sys.argv[1])/'results'
v=r/'validation'
prior=repo/'audit/round-1'
read=lambda p: json.loads(p.read_bytes())
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def rows(p):
    with p.open(newline='') as f:
        return list(csv.DictReader(f))


if not __debug__:
    raise ValueError('Run without Python optimization')
receipt=read(prior/'RECEIPT.json')
assert receipt['verdict']=='FAIL' and receipt['reviewed_commit']=='6ed3d4eefb10ad9e82c64d017b078af82da971eb'
old=read(prior/'submitted_hashes.json')
assert sha(prior/'submitted_hashes.json')==receipt['submitted_result_manifest_sha256']=='348aca462609738baec2c4680bfcf56f4127fa0712350db8cb364811a31f1c97'
for key,h in receipt['sha256'].items():
    if key=='AUDIT_RESPONSE.md' or key.startswith('audit-evidence/'):
        assert sha(prior/key)==h,key
assert sha(prior/'AUDIT_RESPONSE.md')=='652a91c0eb3a7662dce32aba3070d9eb6fb3cd853a6e9c470cf2b644536383f8'
for i in [1,2]:
    assert read(prior/f'audit-evidence/manifests/cold-audit-{i}-result_hashes.json')==old
allowed={'PUBLICATION.md','REPORT.md','DATA_APPENDIX.md','ASSUMPTIONS.md','CLAIMS.md','validation/source_clock.json'}
changed={name for name,h in old.items() if sha(r/name)!=h}
if changed!=allowed:
    raise ValueError(f'Unexpected Round 1 differences or missing revisions: {sorted(changed^allowed)}')
assert sha(prior/'source_clock.json')==old['validation/source_clock.json']
clock=read(v/'source_clock.json')
checks=clock.pop('reserve_diagnostics')
events=clock.pop('notice_coverage')
assert clock==read(prior/'source_clock.json')
# A second aggregate check from the exported interval rows, including the cutover.
obs=rows(v/'reserve_native_observations.csv')
assert sum(int(z['hours']) for z in obs)==checks['active_native_hours']
assert obs[0]['first_applied']==checks['cutover']['first_applied']
assert int(obs[0]['tvl_usd'])==checks['cutover']['tvl_usd']
assert min(int(z['tvl_usd']) for z in obs)==checks['minimum']['tvl_usd']
for threshold in checks['below']:
    assert sum(int(z['hours']) for z in obs if int(z['tvl_usd'])<threshold['threshold_usd'])==threshold['hours']
assert sum(int(z['hours']) for z in obs if float(z['reward_pct'] or 0))==checks['reward_hours']
ratio=math.fsum(int(z['hours'])*(math.log1p(float(z['apy_pct'])/100)-math.log1p(float(z['base_pct'])/100)) for z in obs)
generic=checks['generic']['annualized']
delta=-math.expm1(-ratio/checks['all_hours'])*(1+generic)
assert abs(1e4*delta-checks['generic_minus_base_bp'])<1e-8
assert abs(generic-clock['benchmark_intersections']['aave_usdc']['comparator'])<1e-12
pulls=rows(v/'reserve_extension_requests.csv')
assert len(pulls)==checks['extension_topups']
assert sum(float(p['request_usdc'])>int(p['tvl_usd']) for p in pulls)==checks['extension_exceedances']
# Every official item must get exactly one disposition. The sealed cases stay fixed.
cross=rows(v/'notice_reconciliation.csv')
docs=repo/'inputs/evidence/documents'
ids={i['id'] for file,field in [('incidents','incidents'),('maintenance','scheduled_maintenances')]
     for i in read(docs/f'F8_HL_{file}.json')[field]}
assert ids=={i['id'] for i in cross} and len(ids)==len(cross)
assert all(i['reason'] and i['decision'] for i in cross)
assert sum(i['decision']=='excluded' for i in cross)==events['pre_maintenance']+events['pre_incidents_outside_list']
assert sum(int(z['cases'])>0 for z in rows(v/'event_selection.csv'))==events['eligible']
# Collect the finding-specific checks in the output inventory for the reviewer.
exp=read(v/'exposure.json')
fx=exp['f7']
assert fx['halts']==fx['hash_matches']==len(rows(v/'exposure_halts.csv'))
assert fx['halts']==read(r/'tables/bootstrap_2m.json')['paths_with_halt']
assert sum(m['runs'] for m in exp['down'].values())==len(rows(v/'exposure_down.csv'))
assert exp['base']['trim_hours']==read(r/'tables/ops_census_2m.json')['trims']
pub=(r/'PUBLICATION.md').read_text()
report=(r/'REPORT.md').read_text()
app=(r/'DATA_APPENDIX.md').read_text()
assume=(r/'ASSUMPTIONS.md').read_text()
for key in ['unhedged_usd','matched_usd']:
    val=f"{abs(exp['price']['extension'][key]):,.2f}"
    assert val in pub and val in report
assert 'Changes in the relative prices of the two sides cost' not in pub
for doc in [report,app]:
    assert f"{checks['generic_minus_base_bp']:.2f} basis points" in doc
    assert 'notice_reconciliation.csv' in doc and 'reserve_extension_requests.csv' in doc
    assert f"{events['difference_hours']:g} hours later" in doc
for doc in [report,assume]:
    assert all(phrase in doc for phrase in ['face value','unhedged','same factor','chronological order','premium jumps','drawdown'])
for row in read(v/'panel.json')['perp_reconstruction_validation'].values():
    assert f"{row['mean_bps']:+.2f}" in app
out=dict(previous_commit=receipt['reviewed_commit'],previous_manifest=sha(prior/'submitted_hashes.json'),
         original_results=len(old),unchanged_result_count=len(old)-len(changed),changed=sorted(changed),
         original_clock_fields_unchanged=True,review_evidence_hashes_checked=True,
         protected={k:v for k,v in old.items() if k not in changed},
         all_feed_items_accounted_for=len(ids),halted_hashes_checked=fx['hash_matches'],
         tested_down_scenarios=sum(q['runs'] for q in exp['down'].values()))
(v/'revision.json').write_text(json.dumps(out,indent=2,sort_keys=True,allow_nan=False)+'\n')
print(f"Verified the original review and all {len(old)-len(changed)} protected files. Original clock fields matched.")
