import json, os, fcntl, hashlib, time, copy, httpx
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
def evidence(now):
 with open('market-expansion-price-evidence.json') as f: e=json.load(f)
 if type(e['as_of']) is not int or type(e['expires_at']) is not int or not e['as_of']<=now<e['expires_at'] or type(e['ledger_tip']) is not int or e['ledger_tip']<=0 or e['gas_reserve_credits']!=247 or type(e['gas_price_wei']) is not int or not 0<e['gas_price_wei']<=9000000000000: raise ValueError('invalid evidence')
 candidates=e['candidates']; out={}
 if not isinstance(candidates,dict) or not candidates: raise ValueError('empty candidates')
 for sku,c in candidates.items():
  if not isinstance(sku,str) or not sku or c['grade'] not in ('A','B') or any(type(c[k]) is not int or c[k]<0 for k in ('sale_price','quote_cap','last_1h','last_6h')) or not c['sale_price'] or not c['quote_cap'] or c['last_6h']<2 or not isinstance(c['source_sequences'],list) or len(set(c['source_sequences']))<2 or any(type(x) is not int or x<=0 or x>e['ledger_tip'] for x in c['source_sequences']): raise ValueError('invalid candidate')
  out[sku]=(c['grade'],c['quote_cap'],c['sale_price'])
 return out
def gas():
 r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_gasPrice','params':[]},timeout=15); r.raise_for_status(); j=r.json()
 if j.get('jsonrpc')!='2.0' or j.get('id')!=1 or not isinstance(j.get('result'),str): raise ValueError('gas RPC invalid')
 n=int(j['result'],16)
 if not 0<n<=9000000000000: raise ValueError('gas too high')
def adapter_class(ns):
 class Adapter(ns['Live']):
  def __init__(self,kit,state):
   super().__init__(kit); self.state=state
  def marker(self): return True
  def load(self): return copy.deepcopy(self.state['purchases'])
  def save(self,obj):
   self.state['purchases']=copy.deepcopy(obj); save_state(self.state)
 return Adapter
def run(args,kit):
 try:
  if kit.testing: return {'error':'isolated tests only'}
  with open('market_expansion.lock','a+') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   s=read_state(); ns=source(); live=ns['Live'](kit); w=live.get('/api/restock'); now=time.time()
   if w.get('open') is not True or type(w.get('opens_at')) is not int or type(w.get('closes_at')) is not int or not w['opens_at']<=now<w['closes_at']: return {'error':'restock window closed'}
   skus=evidence(now); gas()
   window=w['opens_at']
   if window in s['attempted_windows']: return {'error':'window already attempted'}
   ns['START']=window; ns['END']=w['closes_at']; ns['S']=skus
   s['attempted_windows'].append(window); save_state(s)
   return ns['execute'](adapter_class(ns)(kit,s))
 except Exception as e: return {'error':'fail closed','detail':str(e)}