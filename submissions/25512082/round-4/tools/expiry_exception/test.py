from pathlib import Path
import datetime,copy

def test(run,kit):
 ns=run.__globals__;core=ns['core']
 old={};exec(Path('discount-regression-snapshot/v2-test.py').read_text(encoding='utf-8'),old)
 old['test'](core['run'],kit)
 now=1796038200
 a={'unit':'u-da07b5d120c1','sku':'G17d416cc','grade':'C','price':9000,'budget':9000,'quantity':1,'confirmed':True}
 b={'unit':'u-f45dafccf102','sku':'G3b1047ec','grade':'C','price':13900,'budget':13900,'quantity':1,'confirmed':True}
 rows=[];units={}
 for x,c,g,l,cap,dt in [(a,8977,205146,26878,482146,'2026-12-01T01:33:24+09:00'),(b,14067,205254,27100,721254,'2026-12-01T03:24:35+09:00')]:
  units[x['unit']]={'sku':x['sku'],'supply_ledger':l,'paid_total_credits':c,'inventory_cost_credits':c,'storage_at_supply_credits':0,'forum_fees_credits':0,'gas_milli':g,'gas_wei':g*10**12,'tx_hash':'0x'+'1'*64,'agreement_price':x['price'],'loss_cap_milli':cap,'cutoff_unix':int(datetime.datetime.fromisoformat(dt).timestamp()),'kind':'food'}
  rows.append({'unit':x['unit'],'sku':x['sku'],'grade':'C','kind':'food','cost':c,'cert':'cert','supplied_at':now-100,'expires_at':4102444800})
 files={'expiry-live-approved.json':copy.deepcopy(ns['MARKER']),'offers.json':{},'offers.archive.json':{},'expiry-cost-evidence.json':{'units':units}}
 chain={'market_fee_bps':100,'network_fee_credits':420,'credit_wei':10**15}; inv={'units':rows}; locked=[False]; calls=[]
 class FakeLock:
  def __enter__(self):assert not locked[0];locked[0]=True
  def __exit__(self,*x):locked[0]=False
 def loader(p):
  if p!='expiry-live-approved.json':assert locked[0]
  return files[p]
 def fetch(k,p,auth):
  assert locked[0];calls.append((p,auth));return chain if p=='/api/chain' else inv
 def issue(a,k,i,o,ar,e,c,n,p):
  assert locked[0] and p is True
  return core['issue'](a,k,i,o,ar,e,c,n,False)
 execute=ns['execute']; oldsign=kit.sign_jwt;kit.sign_jwt=lambda p,r:'mock.jwt.signature'
 try:
  def go(x):return execute(x,kit,loader,FakeLock,fetch,lambda:now,issue)
  marker=files.pop('expiry-live-approved.json');assert 'error' in go(a);files['expiry-live-approved.json']=marker
  assert go(a)['checkout_jwt']=='mock.jwt.signature'
  assert go(a)['error']=='reserved or consumed'
  assert go(b)['checkout_jwt']=='mock.jwt.signature'
  assert calls[:2]==[('/api/chain',False),('/api/inventory',True)]
  files['offers.json']={a['unit']:now}
  orig=core['LIMIT'];core['LIMIT']=1203399
  try:assert go(b)['error']=='limit'
  finally:core['LIMIT']=orig
  files['offers.json']={a['unit']:True};assert go(b)['error']=='offers schema'
  files['offers.json']={};files['offers.archive.json']={a['unit']:0};assert go(b)['error']=='archive schema'
 finally:kit.sign_jwt=oldsign
