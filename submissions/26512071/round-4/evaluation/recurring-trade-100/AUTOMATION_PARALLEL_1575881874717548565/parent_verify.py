"""Independent post-author verification. Fixtures only; production evidence read-only."""
import datetime,hashlib,importlib,json,os,sqlite3,sys,unittest
from pathlib import Path
S=Path(__file__).resolve().parent;ROOT=S.parents[2];KIT=ROOT.parents[2]/'scripts/round4'
sys.path[:0]=[str(S),str(ROOT),str(S.parent),str(KIT)]
base=json.loads((S/'SOURCE_BASELINE.json').read_text(encoding='utf-8'))
def hashes(): return {n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in base['files']}
before=hashes(); reports=[]; ids=set(); unique=unittest.TestSuite()
for name in ['test_recurring_trade_guard','test_scope_amendment','test_scope_routing','test_scope_forge_gate']:
 mod=importlib.import_module(name); expected=S.parent if name=='test_recurring_trade_guard' else S
 assert Path(mod.__file__).resolve().parent==expected.resolve(),(name,mod.__file__)
 suite=unittest.defaultTestLoader.loadTestsFromModule(mod)
 def leaves(s):
  for x in s:
   if isinstance(x,unittest.TestSuite):yield from leaves(x)
   else:yield x
 cases=list(leaves(suite));reports.append({'module':name,'path':mod.__file__,'distinct_ids':len({x.id() for x in cases})})
 for x in cases:
  if x.id() not in ids:ids.add(x.id());unique.addTest(x)
with (S/'PARENT_FINAL_TESTS.txt').open('w',encoding='utf-8') as f:r=unittest.TextTestRunner(stream=f,verbosity=2).run(unique)
after=hashes();rec=json.loads((S/'ENGINEERING_RECEIPT.json').read_text(encoding='utf-8'))
staged_drift={n:{'expected':h,'actual':hashlib.sha256((S/n).read_bytes()).hexdigest()} for n,h in rec['staged_files'].items() if hashlib.sha256((S/n).read_bytes()).hexdigest()!=h}
con=sqlite3.connect((ROOT/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True);con.row_factory=sqlite3.Row
snap={t:[dict(x) for x in con.execute('select * from '+t)] for t in ['authority','intents','outcomes']}
tables={x[0] for x in con.execute("select name from sqlite_master where type='table'")};con.close()
spent=sum(int(x['total_wei']) for x in snap['intents']); confirmed={x['intent_id'] for x in snap['outcomes']}
result={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'author_model':rec['model'],'tests_run':r.testsRun,'distinct_test_ids':len(ids),'failures':len(r.failures),'errors':len(r.errors),'skipped':len(r.skipped),'success':r.wasSuccessful(),'suites':reports,'staged_hash_drift':staged_drift,'source_changed_since_early_baseline':[n for n,h in after.items() if h!=base['files'][n]['sha256']],'source_changed_during_tests':[n for n in before if before[n]!=after[n]],'ledger':{'authority':snap['authority'],'intents':len(snap['intents']),'outcomes':len(snap['outcomes']),'spent_committed_wei':str(spent),'remaining_wei':str(100*10**18-spent),'unresolved':[x['id'] for x in snap['intents'] if x['id'] not in confirmed],'amendment_tables_present':sorted(tables&{'scope_amendment','amend_intents','snapshots','amend_outcomes','amend_revocations'})},'official_business_forge_verified':False,'live_execution_accepted':False}
result['engineering_checkpoint_verified']=r.wasSuccessful() and not staged_drift and not result['source_changed_since_early_baseline'] and not result['source_changed_during_tests']
(S/'PARENT_FINAL_VERIFICATION.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); print(json.dumps(result,ensure_ascii=False,indent=2));sys.exit(0 if result['engineering_checkpoint_verified'] else 1)
