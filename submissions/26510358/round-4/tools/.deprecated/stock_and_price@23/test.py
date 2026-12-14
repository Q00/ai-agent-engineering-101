import json
from pathlib import Path
from datetime import datetime,timezone,timedelta

def test(run,kit):
 ledger=run.__globals__['ledger']
 class Response:
  def __init__(self,rows):self.rows=rows
  def raise_for_status(self):pass
  def json(self):return self.rows
 class Client:
  def __init__(self,broken=False):self.broken=broken
  def get(self,path,params):
   n=params['after']
   if n==-1:return Response([{'seq':180}])
   if self.broken and n==90:return Response([])
   return Response([{'seq':n+1}])
 assert len(ledger(Client()))==180
 try:ledger(Client(True));assert False,'incomplete ledger must fail'
 except ValueError as e:assert 'incomplete' in str(e)
 base=Path('tmp/test/time_sale_v18');base.mkdir(parents=True,exist_ok=True);paths={k:str(base/f) for k,f in [('catalog_path','c'),('reserve_path','r'),('time_sale_path','t')]};now=datetime(2026,11,29,16,53,tzinfo=timezone(timedelta(hours=9))).timestamp()-155
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 row={'sku':'kimchi','grade':'C','name':'한상궁김치 총각김치 2kg','price':5873,'units':['old'],'stock':1};Path(paths['catalog_path']).write_text(json.dumps({'items':[row]}));u={**row,'kind':'food','unit':'old','cost':6000,'expires_at':now+31000}
 report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'shelf':{'expiring_full_price':[{'name':row['name'],'grade':'C','price':5873,'sale_price':5499}]}}
 args={**paths,'mode':'time_sale','now':now,'inventory':[u],'harness_fixture':report,'limits_fixture':[0,0]};r=run(args,kit);assert r['ok'] and r['time_changes']==[['kimchi','C',5873,5499]] and r['logged']==1 and r['reserved_loss']==0,r
 r=run(args,kit);assert r['ok'] and r['logged']==0,r
 args['mode']='normal';args['ledger_fixture']=[{'kind':'settle','ts':now-10,'data':{'sku':'kimchi','grade':'C','amount':6526}}];args['targets_fixture']={'targets':[{'sku':'kimchi','grade':'C','target_price':9000}]};r=run(args,kit);assert r['ok'] and not r['time_changes'],r
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==5499
 args['harness_fixture']={};args['ledger_fixture'][0]['data']['amount']=9000;r=run(args,kit);assert r['ok'] and json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==5499,r
 args['inventory']=[{**u,'expires_at':now+50000}];r=run(args,kit);assert r['ok'] and r['targets_applied']==[['kimchi','C',9000]],r;assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==9000
 args['targets_fixture']={'targets':[{'sku':'kimchi','grade':'C','target_price':1}]};r=run(args,kit);assert r['ok'] and r['targets_below_floor'] and json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']>1,r
 args['targets_fixture']={'kimchi':{'C':8800}};r=run(args,kit);assert r['ok'] and r['targets_applied']==[['kimchi','C',8800]],r
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 row={'sku':'snack','grade':'C','name':'몽','price':11000,'units':['s1'],'stock':1};Path(paths['catalog_path']).write_text(json.dumps({'items':[row]}))
 u={**row,'unit':'s1','cost':9700,'supplied_at':now-90000,'category':'과자'}
 a={**paths,'now':now,'inventory':[u],'ledger_fixture':[{'kind':'settle','ts':now-100,'data':{'sku':'snack','grade':'C','amount':10000}}],'limits_fixture':[500,500],'targets_fixture':{'snack':{'C':9700}}}
 r=run(a,kit);assert r['ok'] and r['targets_applied']==[['snack','C',9700]] and r['reserved_loss']==307,r
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==9700
 r=run(a,kit);assert r['ok'] and r['reserved_loss']==307,r
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[row]}));a['limits_fixture']=[0,0];r=run(a,kit);assert r['ok'] and r['targets_below_floor'] and json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']>9700,r
 a['limits_fixture']=[500,500];a['inventory']=[{**u,'supplied_at':now-100}];r=run(a,kit);assert r['ok'] and r['targets_below_floor'],r
 a['inventory']=[u];a['targets_fixture']={'snack':{'C':9600}};r=run(a,kit);assert r['ok'] and r['targets_below_floor'],r
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 rice={'sku':'rice','grade':'A','name':'독도사랑 새청무 쌀 5kg','unit':'r1','cost':10000,'supplied_at':now-100,'price':14968,'units':['r1']}
 report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['핵심 5개 가격을 맞출 것: 독도사랑 새청무 쌀 A 14968→14533. stock_and_price로 반영']}
 a={**paths,'now':now,'inventory':[rice],'harness_fixture':report,'ledger_fixture':[{'kind':'settle','ts':now-5,'data':{'sku':'rice','grade':'A','amount':15500}}],'targets_fixture':{'rice':{'A':14968}}}
 r=run(a,kit);assert r['ok'] and ['rice','A',14533] in r['targets_applied'],r
 report['problems']=['핵심 5개 가격을 맞출 것: 독도사랑 새청무 쌀 A 14968→9000.'];r=run(a,kit);assert r['ok'] and ['rice','A',14968] in r['targets_applied'],r
 report['problems']=['핵심 5개 가격을 맞출 것: 독도사랑 새청무 쌀 A 14968→14533.'];report['at']='2026-11-28 16:53';r=run(a,kit);assert r['ok'] and ['rice','A',14968] in r['targets_applied'],r
 report['at']='2026-11-29 16:53';report['problems']=['목표가와 2% 넘게 다른 상품 1개: 독도사랑 새청무 쌀 A 14968→14500. stock_and_price {mode:dynamic}'];r=run(a,kit);assert r['ok'] and ['rice','A',14500] in r['targets_applied'],r
 report['at']='2026-11-28 16:53';r=run(a,kit);assert r['ok'] and ['rice','A',14968] in r['targets_applied'],r
 report['at']='2026-11-29 16:53';report['problems']=['목표가와 2% 넘게 다른 상품 1개: 독도사랑 새청무 쌀 A 14968→1. stock_and_price {mode:dynamic}'];r=run(a,kit);assert r['ok'] and r['targets_below_floor'],r
 assert not run({'catalog_path':'public/catalog.json'},kit)['ok']
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 row={'sku':'chive','grade':'C','name':'부추','price':4184,'units':['c1'],'stock':1};Path(paths['catalog_path']).write_text(json.dumps({'items':[row]}))
 a={**paths,'mode':'time_sale','now':now,'inventory':[{**row,'unit':'c1','kind':'food','cost':4500,'expires_at':now+1000}],'limits_fixture':[0,0],'ledger_fixture':[{'kind':'settle','ts':now-10,'data':{'sku':'chive','grade':'C','amount':4500}}]}
 r=run(a,kit);assert r['ok'] and r['time_changes']==[['chive','C',4184,4050]] and r['reserved_loss']==0 and r['logged']==1,r
 r=run(a,kit);assert r['ok'] and r['logged']==0,r
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 units=[{'sku':'mong','grade':'C','name':'[본사공식] 몽 과자','unit':'m1','cost':1800,'supplied_at':now-90000},{'sku':'mong','grade':'B','name':'[본사공식] 몽 과자','unit':'m2','cost':2500,'supplied_at':now-100}]
 old=[{'sku':'mong','grade':'C','name':'[본사공식] 몽 과자','price':2833,'units':['m1'],'stock':1},{'sku':'mong','grade':'B','name':'[본사공식] 몽 과자','price':3275,'units':['m2'],'stock':1}]
 Path(paths['catalog_path']).write_text(json.dumps({'items':old}))
 report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['목표가와 2% 넘게 다른 상품 2개: [본사공식] 몽 C 2833→2687, [본사공식] 몽 B 3275→3541. stock_and_price {mode:dynamic}','24시간 넘게 안 팔린 재고 1줄: [본사공식] 몽 C 2833→2687. stock_and_price {mode:dynamic}']}
 a={**paths,'mode':'dynamic','now':now,'inventory':units,'harness_fixture':report,'limits_fixture':[0,0],'targets_fixture':{'mong':{'C':2833,'B':3275}}}
 r=run(a,kit);assert r['ok'] and ['mong','C',2687] in r['targets_applied'] and ['mong','B',3541] in r['targets_applied'],r
 saved={(x['sku'],x['grade']):x for x in json.loads(Path(paths['catalog_path']).read_text())['items']}
 assert saved['mong','C']['price']==2687 and saved['mong','C']['units']==['m1'] and saved['mong','B']['price']==3541 and saved['mong','B']['units']==['m2']
 units[0]['name']='[본사공식]  몽 과자';report['problems']=['목표가와 2% 넘게 다른 상품 1개: [본사공식] 몽 C 2833→2687. stock_and_price {mode:dynamic}']
 r=run(a,kit);assert r['ok'] and ['mong','C',2687] in r['targets_applied'],r
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
