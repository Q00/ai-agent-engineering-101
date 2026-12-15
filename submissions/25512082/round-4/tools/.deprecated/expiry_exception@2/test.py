from pathlib import Path
import copy,datetime

def test(run,kit):
 now=1796038200
 a={'unit':'u-da07b5d120c1','sku':'G17d416cc','grade':'C','price':9000,'budget':9000,'quantity':1,'confirmed':True}
 b={'unit':'u-f45dafccf102','sku':'G3b1047ec','grade':'C','price':13900,'budget':13900,'quantity':1,'confirmed':True}
 def mk():
  units={}; rows=[]
  for x,c,g,l,cap,dt in [(a,8977,205146,26878,482146,'2026-12-01T01:33:24+09:00'),(b,14067,205254,27100,721254,'2026-12-01T03:24:35+09:00')]:
   units[x['unit']]={'sku':x['sku'],'supply_ledger':l,'paid_total_credits':c,'inventory_cost_credits':c,'storage_at_supply_credits':0,'forum_fees_credits':0,'gas_milli':g,'gas_wei':g*10**12,'tx_hash':'0x'+'1'*64,'agreement_price':x['price'],'loss_cap_milli':cap,'cutoff_unix':int(datetime.datetime.fromisoformat(dt).timestamp()),'kind':'food'}
   rows.append({'unit':x['unit'],'sku':x['sku'],'grade':'C','kind':'food','cost':c,'cert':'cert','supplied_at':now-100,'expires_at':4102444800})
  return {'inventory':{'units':rows},'offers':{},'archive':{},'evidence':{'units':units},'chain':{'market_fee_bps':100,'network_fee_credits':420,'credit_wei':10**15},'now':now}
 old=kit.sign_jwt; kit.sign_jwt=lambda p,r:'mock.jwt.signature'
 try:
  for x in (a,b):
   m=mk(); out=run(dict(x,_mock=m),kit); assert out['checkout_jwt']=='mock.jwt.signature' and m['offers'][x['unit']]==now
  for change in ({'unit':'bad'},{'sku':'bad'},{'grade':'B'},{'price':8999},{'budget':8999},{'quantity':2},{'confirmed':False}):
   m=mk(); x=dict(a); x.update(change); assert 'error' in run(dict(x,_mock=m),kit)
  for kind in ('reserved','archive','archive_missing','missing','duplicate','deadline','expiry','goods','cost','cert','evidence_missing','gas','fee_bps','fee_network','credit','loss_cap','storage','ledger','tx','limit','sku_inventory'):
   m=mk(); row=m['inventory']['units'][0]; ev=m['evidence']['units'][a['unit']]
   if kind=='reserved':m['offers'][a['unit']]=now
   if kind=='archive':m['archive'][a['unit']]={}
   if kind=='archive_missing':m['archive']=None
   if kind=='missing':m['inventory']['units']=[]
   if kind=='duplicate':m['inventory']['units'].append(copy.deepcopy(row))
   if kind=='deadline':m['now']=4102444800
   if kind=='expiry':row['expires_at']=now+3600
   if kind=='goods':row['kind']='goods'
   if kind=='cost':row['cost']+=1
   if kind=='cert':row['cert']=''
   if kind=='evidence_missing':m['evidence']=None
   if kind=='gas':ev['gas_milli']+=1
   if kind=='fee_bps':m['chain']['market_fee_bps']+=1
   if kind=='fee_network':m['chain']['network_fee_credits']+=1
   if kind=='credit':m['chain']['credit_wei']+=1
   if kind=='loss_cap':ev['loss_cap_milli']+=1
   if kind=='storage':ev['storage_at_supply_credits']+=1
   if kind=='ledger':ev['supply_ledger']+=1
   if kind=='tx':ev['tx_hash']='bad'
   if kind=='sku_inventory':row['sku']='bad'
   if kind=='limit':m['offers'][b['unit']]=now; run.__globals__['LIMIT']=1203399
   try:assert 'error' in run(dict(a,_mock=m),kit),kind
   finally:run.__globals__['LIMIT']=1203400
  logic={}; tests={}; p=Path('tools/checkout_offer/logic.py'); q=Path('tools/checkout_offer/test.py')
  exec(compile(p.read_text(),str(p),'exec'),logic); exec(compile(q.read_text(),str(q),'exec'),tests); tests['test'](logic['run'],kit)
 finally:kit.sign_jwt=old
