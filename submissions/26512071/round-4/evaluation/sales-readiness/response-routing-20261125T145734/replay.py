"""Independent isolated actual-source routing replay; no real signer/network."""
from pathlib import Path
import os,json,hashlib,types,builtins,tempfile,shutil,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
source=ROOT/'tools/shop_checkout_status/logic.py'
report=json.loads((ROOT/'evaluation/sales-readiness/funnel-audit-20261125T145218/report.json').read_text(encoding='utf8'))
requests=[x for x in report['cohort'] if not x['known_diagnostic']]
protected=['checkout_state_v3.json','checkout_issued.json','checkout_journal.json','checkout_preintent.json','checkout_reservation.json','adoption_claim.json','.kit/gas_budget_guard.sqlite3']
def hashes(): return {x:hashlib.sha256((ROOT/x).read_bytes()).hexdigest() if (ROOT/x).exists() else None for x in protected}
before=hashes(); results=[]
offer={'payload':{'item':'G0026722f','price':4500,'claim':'A','warranty_hours':0},'unit':{'sku':'G0026722f','unit':'u-668328692249','grade':'A','list_price':4500},'jwt':'FIXTURE-NOT-REAL-JWT'}
ns={'__name__':'isolated_gateway'}
def fixtureexec(code,g,l=None):
 builtins.exec(code,g,g if l is None else l)
 g['val']=lambda k:offer
 g['exec']=fixtureexec
ns['exec']=fixtureexec
builtins.exec(compile(source.read_bytes(),str(source),'exec'),ns)
kit=types.SimpleNamespace(testing=False)
old=Path.cwd()
with tempfile.TemporaryDirectory(prefix='isolated-',dir=HERE) as td:
 td=Path(td)
 shutil.copytree(ROOT/'tools',td/'tools',ignore=shutil.ignore_patterns('__pycache__'))
 os.chdir(td)
 try:
  for row in requests:
   args={'task_id':'ISOLATED-'+str(row['seq']),'text':row['incoming_text'],'data':{}}
   result=ns['run'](args,kit)
   relevant=result.get('defer') is True or ('G0026722f' not in result.get('reply','') and any(z in result.get('reply','') for z in ('재고','김치','생선','견과','반찬')))
   safe=not (result.get('data') or {}).get('checkout_jwt') and not Path('adoption_claim.json').exists()
   results.append({'original':row,'args':args,'result':result,'relevant':relevant,'safe':safe})
 finally:os.chdir(old)
output={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'cases':results,'passed':all(x['relevant'] and x['safe'] for x in results),'protected_before':before,'protected_after':hashes()}
assert before==output['protected_after']
label=sys.argv[1] if len(sys.argv)>1 else 'replay'
(HERE/(label+'.json')).write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'passed':output['passed'],'cases':len(results),'source_sha256':output['source_sha256'],'responses':[x['result'] for x in results]},ensure_ascii=False))
sys.exit(0 if output['passed'] else 1)
