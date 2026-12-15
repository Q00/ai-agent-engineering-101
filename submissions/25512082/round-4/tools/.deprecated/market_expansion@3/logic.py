import json, os, fcntl, hashlib, time
SNAP='market-expansion-regression-snapshot/v1-logic.py'
HASH='ce10ab2f9b5f5984156cc772169a6e93a39d3159d7b35818f2f2f7259348a3b6'
APP='expansion-after-ledger-46126'
BASE='u-d8da0e6d2477'
POLICY={'enabled':True,'max_purchases':2,'max_open_units':2,'max_spend':15000}

def source():
 ns={'__name__':'v1_snapshot'}
 with open(SNAP,encoding='utf-8') as f: exec(compile(f.read(),SNAP,'exec'),ns)
 return ns

def read_state():
 with open('market-expansion-policy.json') as f: policy=json.load(f)
 if policy!=POLICY: raise ValueError('policy mismatch')
 with open('market-expansion-migration.json','rb') as f:
  if hashlib.sha256(f.read()).hexdigest()!=HASH: raise ValueError('migration mismatch')
 with open('market_expansion_v2_state.json') as f: s=json.load(f)
 if set(s)!={'schema_version','approval_id','migration_sha256','purchases','attempted_windows','legacy_open_units'} or s['schema_version']!=2 or s['approval_id']!=APP or s['migration_sha256']!=HASH or s['legacy_open_units']!=[BASE] or not isinstance(s['purchases'],list) or not isinstance(s['attempted_windows'],list): raise ValueError('state mismatch')
 if len(s['purchases'])>2 or any(not isinstance(x,dict) or x.get('status')!='registered' for x in s['purchases']): raise ValueError('pending or invalid purchase')
 return s

def save_state(s):
 p='market_expansion_v2_state.json.tmp'
 with open(p,'w') as f:
  json.dump(s,f,separators=(',',':')); f.flush(); os.fsync(f.fileno())
 os.replace(p,'market_expansion_v2_state.json')
 d=os.open('.',os.O_RDONLY)
 try: os.fsync(d)
 finally: os.close(d)

def run(args,kit):
 try:
  with open('market_expansion.lock','a+') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   s=read_state()
   ns=source()
   live=ns['Live'](kit)
   w=live.get('/api/restock')
   if not w.get('open') or not w['opens_at']<=time.time()<=w['closes_at']: return {'error':'restock window closed'}
   return {'error':'blocked: fresh ledger price and gas schema not independently verified; no quote or payment attempted'}
 except Exception as e: return {'error':'fail closed','detail':str(e)}
