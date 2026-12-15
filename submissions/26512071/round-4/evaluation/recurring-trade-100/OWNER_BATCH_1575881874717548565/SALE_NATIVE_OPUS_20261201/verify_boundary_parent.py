"""Parent independent execution; source never altered, only task-local receipts."""
import pathlib, subprocess, os, json, hashlib, time
H=pathlib.Path(__file__).resolve().parent
R=H.parents[3]
P=R/'.venv/Scripts/python.exe'
O=H/'parent_receipts'; O.mkdir(exist_ok=True)
rows=[]
def run(label,args,env=None):
 t=time.time(); p=subprocess.run([str(P),*args],cwd=str(H),env=env or dict(os.environ,PYTHONIOENCODING='utf-8'),capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=240)
 (O/(label+'.stdout.txt')).write_text(p.stdout,encoding='utf-8');(O/(label+'.stderr.txt')).write_text(p.stderr,encoding='utf-8')
 rows.append({'label':label,'argv':[str(P),*args],'cwd':str(H),'exit_code':p.returncode,'seconds':time.time()-t})
 print(label,p.returncode,p.stderr[-250:],flush=True)
run('RED_original',['test_boundary_ownership.py','Boundary.test_red1_foreign_concurrent_grant_cannot_steal_permit','Boundary.test_red2_wrong_shop_url_refused','Boundary.test_red3_two_concurrent_owners_distinct_permits'],dict(os.environ,SALE_NATIVE_MODULE=str(H/'boundary_before/sale_native.py'),PYTHONIOENCODING='utf-8'))
for f in ['test_boundary_ownership.py','test_sale_native.py','test_hermes_correction.py','test_boundary_toolbox.py','test_service_composition.py','pricing_patch_proposal/test_pricing_patch_proposal.py']:
 run(pathlib.Path(f).stem,[f])
run('plan',['sale_service_compose.py','plan']);run('rollback',['sale_native.py','rollback'])
before=json.loads((H/'BOUNDARY_AUTHOR_BEFORE.json').read_text())
protected={f:hashlib.sha256((R/f).read_bytes()).hexdigest()==h for f,h in before.items() if not f.endswith('/sale_native.py') and not f.endswith('\\sale_native.py')}
stream=[json.loads(l) for l in (H/'BOUNDARY_AUTHOR_STREAM.jsonl').read_text(encoding='utf-8').splitlines()]
author=[x for x in stream if x.get('type')=='result'][-1]
report={'executions':rows,'protected_launch_hold_unchanged':protected,'actual_model':list(author['modelUsage']),'cost_usd':author['total_cost_usd'],'reported_turns':author['num_turns'],'configured_max_turns':20,'runtime_turn_cap_discrepancy':author['num_turns']>20,'author_subtype':author['subtype'],'source_hashes':{str(p.relative_to(H)):hashlib.sha256(p.read_bytes()).hexdigest() for p in H.rglob('*.py') if 'boundary_before' not in str(p)},'production_deployed':False,'ready':False}
(O/'PARENT_EXECUTION.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({'protected':protected,'actual_model':report['actual_model'],'cost':report['cost_usd'],'turns':report['reported_turns']}))
