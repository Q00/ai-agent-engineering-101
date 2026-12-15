"""Parent-owned source closure transport. Check-only; never migrates, initializes, forges or executes business code."""
from pathlib import Path
import hashlib,json,sqlite3,sys
S=Path(__file__).resolve().parent;R=S.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def check():
 m=json.loads((S/'RELEASE_SOURCE_CLOSURE.json').read_text(encoding='utf-8'))
 drift=[]
 for namespace,base in [('root',R),('stage',S),('prior',S.parent/'SCOPE_EXPANSION_1575830041672032368'),('sdk',R.parents[2]/'scripts/round4')]:
  for rel,h in m[namespace].items():
   p=base/rel
   if not p.is_file() or sha(p)!=h:drift.append(namespace+':'+rel)
 db=R/'.kit/recurring_trade_100_v1.sqlite3'
 # No helper initialization: inspect only immutable existing authority and exact row schema.
 c=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
 try:
  authority=c.execute('select id,scope,init_id,created from authority').fetchall()
  tables=[r[0] for r in c.execute("select name from sqlite_master where type='table'")]
 finally:c.close()
 expected=json.loads((S/'SOURCE_BASELINE.json').read_text(encoding='utf-8'))['authority']
 # canonical dict equality from exact raw baseline column shape
 actual=[dict(zip(('id','scope','init_id','created'),r)) for r in authority]
 match=actual==expected
 return {'source_closure_ok':not drift,'drift':drift,'authority_preserved':match,'init_ids':[r[2] for r in authority],
         'tables':tables,'ok':not drift and match,'check_only':True,'migration_approved':False,
         'execution_allowed':False,'official_business_artifact_exists':False,
         'note':'Source closure check is not release execution approval. Missing official artifact and ownerbatch schema integration remain blockers.'}
if __name__=='__main__':
 out=check();print(json.dumps(out,indent=2));sys.exit(0 if out['ok'] else 1)
