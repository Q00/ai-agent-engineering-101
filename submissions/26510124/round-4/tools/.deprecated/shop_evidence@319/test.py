import json
from pathlib import Path
from unittest.mock import patch

def test(run,kit):
 class R:
  def __init__(self,j,code=200):self.j=j;self.code=code
  def raise_for_status(self):
   if self.code>=400:raise RuntimeError('HTTP '+str(self.code))
  def json(self):return self.j
 base={'chain':{'rpc':'https://rpc-testnet.maroo.io','credit_wei':1000,'market_fee_bps':100,'network_fee_credits':420},'catalog':[{'sku':'s1','kind':'tea','name':'Tea','list_price':50,'catalog_extra':'keep'},{'sku':'zz','kind':'cup','name':'Cup','list_price':9}],'demand':[],'restock':{'round':4,'now':1000,'opens_at':1100},'forum':[]}
 book=[[{'seq':1,'round':4,'kind':'note'},{'seq':2,'round':4,'kind':'note'}],[{'seq':3,'round':4,'kind':'note'}]]
 def scenario(npages,step,inv_fail=False):
  clock={'t':20000.0};log=[];pages=book[:npages]
  def get(url,headers=None,params=None,timeout=None):
   assert url.startswith(kit.market+'/api/'),url
   p=url.rsplit('/',1)[-1];log.append(('get',p,clock['t'],dict(headers or {})))
   if p=='ledger':
    after=params['after'];clock['t']+=step;rest=[pg for pg in pages if pg[0]['seq']>after]
    return R(json.loads(json.dumps(rest[0])) if rest else [])
   if p=='inventory':
    if inv_fail:return R({'error':'unavailable'},503)
    g='B' if clock['t']<20030 else 'C'
    return R({'units':[{'unit':'u1','sku':'s1','kind':'tea','grade':g,'cost':10,'storage_cost':1,'supplied_at':19000,'expires_at':30000,'cert':{'cert':{'grade':'A'}},'unit_extra':'keep'}],'start':5000,'storage_per_day':.12,'goods_lose_a_grade_every_hours':48,'storage_due_with_next_lot':7,'inventory_extra':{'x':1}})
   assert p in base,'unexpected path '+p
   return R(json.loads(json.dumps(base[p])))
  def post(url,**kw):
   assert url=='https://rpc-testnet.maroo.io',url
   log.append(('post',kw['json']['method'],clock['t']));return R({'jsonrpc':'2.0','id':1,'result':'0x0'})
  with patch('time.time',lambda:clock['t']),patch('httpx.get',get),patch('httpx.post',post):r=run({},kit)
  e=json.loads(Path('state/shop/evidence.json').read_text());raw=json.loads(Path('state/shop/evidence_raw.json').read_text());o=json.loads(Path('state/shop/observed.json').read_text())
  assert e==o
  inv_idx=[i for i,x in enumerate(log) if x[0]=='get' and x[1]=='inventory']
  work_idx=[i for i,x in enumerate(log) if x[0]=='post' or x[1]=='ledger']
  assert inv_idx and work_idx and inv_idx[-1]>max(work_idx),log
  assert log[inv_idx[-1]][3].get('Authorization','').startswith('Bearer ')
  assert e['observed_at']==20000 and raw['observed_at']==20000 and raw['restock_received_at']==20000 and e['service']['checked_at']==20000
  assert e['next_supply_at']==20100 and r['next_supply_at']==20100
  assert raw['reconciliation']['ledger_complete'] is True and r['ledger_complete'] is True
  assert raw['rpc_nonce_latest']['result']=='0x0' and raw['rpc_nonce_pending']['result']=='0x0' and raw['rpc_balance']['result']=='0x0'
  assert raw['raw']['catalog'][0]['catalog_extra']=='keep' and len(raw['raw']['catalog'])==2
  assert e['money']['pending_outgoing_wei'] is None and e['forum_due_credits'] is None
  assert e['service']['unresolved'][0]['id']=='reconciliation' and r['status']=='incomplete' and raw['reconciliation']['complete'] is False
  return r,e,raw,log,inv_idx
 r,e,raw,log,inv_idx=scenario(0,0)
 assert raw['raw']['ledger']==[] and r['ledger_rows']==0
 u=e['units'][0]
 assert u['grade']=='B' and u['grade_observed_at']==20000 and raw['inventory_observed_at']==20000 and u['supply_grade']=='A'
 assert raw['raw']['inventory']['inventory_extra']=={'x':1} and raw['raw']['inventory']['units'][0]['unit_extra']=='keep'
 assert e['catalog']=={'s1':{'kind':'tea','name':'Tea','list_price':50}}
 assert e['rules']['storage_per_day_bps']==1200 and e['rules']['goods_hold_seconds']==172800 and e['storage_due_credits']==7 and e['launch']['capital_credits']==5000
 assert not any(x.startswith('inventory') for x in r['errors'])
 r,e,raw,log,inv_idx=scenario(2,15)
 assert len([x for x in log if x[0]=='get' and x[1]=='ledger'])==3
 assert [x['seq'] for x in raw['raw']['ledger']]==[1,2,3] and r['ledger_rows']==3
 assert log[inv_idx[-1]][2]==20045
 u=e['units'][0]
 assert u['grade']=='C' and u['grade_observed_at']==20045 and raw['inventory_observed_at']==20045 and r['inventory_observed_at']==20045
 assert raw['raw']['inventory']['units'][0]['grade']=='C' and raw['raw']['inventory']['inventory_extra']=={'x':1}
 assert e['observed_at']==20000 and raw['restock_received_at']==20000 and e['next_supply_at']==20100
 r,e,raw,log,inv_idx=scenario(2,15,True)
 assert e['units']==[] and r['units']==0 and raw['raw']['inventory'] is None
 assert raw['inventory_observed_at'] is None and r['inventory_observed_at'] is None
 assert any(x.startswith('inventory: ') for x in e['errors']) and any(x.startswith('inventory: ') for x in r['errors'])
 assert [x['seq'] for x in raw['raw']['ledger']]==[1,2,3] and raw['reconciliation']['ledger_complete'] is True
 assert e['catalog']=={} and e['storage_due_credits'] is None and e['launch']['capital_credits'] is None
 assert e['observed_at']==20000 and raw['restock_received_at']==20000
