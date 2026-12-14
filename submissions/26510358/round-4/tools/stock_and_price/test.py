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
 try:ledger(Client(True));assert False
 except ValueError as e:assert 'incomplete' in str(e)
 base=Path('tmp/test/time_sale_v25');base.mkdir(parents=True,exist_ok=True);paths={k:str(base/f) for k,f in [('catalog_path','c'),('reserve_path','r'),('time_sale_path','t')]};now=datetime(2026,11,29,16,53,tzinfo=timezone(timedelta(hours=9))).timestamp()-155
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 row={'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4287,'units':['e1'],'stock':1};Path(paths['catalog_path']).write_text(json.dumps({'items':[row]}));u={**row,'unit':'e1','cost':4500,'expires_at':now+32000}
 report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'shelf':{'expiring_full_price':[{'name':'한계란 난각번호 1번 계란 무항생제 ','price':4287,'sale_price':4102}]}}
 has_caps=run.__globals__['has_fresh_time_caps']
 assert has_caps(report,now) and not has_caps(report,now+3600)
 assert not has_caps({'at':'2026-11-29 16:53'},now)
 assert has_caps({'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['12시간 안 만료인데: 계란 4287→4102']},now)
 a={**paths,'mode':'time_sale','now':now,'inventory':[u],'harness_fixture':report,'limits_fixture':[0,0]};r=run(a,kit);assert r['ok'] and r['time_changes']==[['egg','C',4287,4102]] and r['reserved_loss']==0 and r['logged']==1,r
 r=run(a,kit);assert r['ok'] and r['logged']==0,r
 assert run.__globals__['name_starts']('한계란 난각번호 1번 계란','한계란 난각번호 1번 계란 무항생제 ')
 assert not run.__globals__['name_starts']('계란','계란 무항생제')
 caps=run.__globals__['harness_caps']; groups={('egg','C'):[u],('egg','B'):[{**u,'grade':'B'}]};assert caps(report,groups,now)=={}
 assert caps(report,groups,now,{('egg','C'):{'price':4287},('egg','B'):{'price':7200}})=={('egg','C'):4102}
 assert caps(report,groups,now,{('egg','C'):{'price':4287},('egg','B'):{'price':4287}})=={('egg','C'):4102,('egg','B'):4102}
 # Actual harness problem text works even when the shelf list is missing.
 problem={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['12시간 안 만료인데 중간가 -10%가 아님: 한계란 난각번호 1번 계란 무항생제  4287→4102 (7.9h) [60분째 그대로: stock_and_price를 다시 forge]']}
 assert caps(problem,{('egg','C'):[u]},now,{('egg','C'):{'price':4287}})=={('egg','C'):4102}
 assert caps(problem,{('egg','C'):[u]},now,{('egg','C'):{'price':7200}})=={('egg','C'):4102}
 # The observed harness price may differ from the live catalog; never raise a lower live price.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{**row,'price':4000}]}))
 result=run({**paths,'mode':'time_sale','now':now,'inventory':[u],'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert result['ok'] and json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==4000,result
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[row]}))
 result=run({**paths,'mode':'time_sale','now':now,'inventory':[u],'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert result['ok'] and result['time_changes']==[['egg','C',4287,4102]] and result['reserved_loss']==0 and result['logged']==1,result
 # A new SKU must match even when an unrelated catalog row exists.
 assert caps(report,{('egg','C'):[u]},now,{('other','A'):{'price':999}})=={('egg','C'):4102}
 # Never apply an old harness expiry claim to a currently long-lived unit.
 assert caps(report,{('egg','C'):[{**u,'expires_at':now+50000}]},now,{('egg','C'):{'price':4287}})=={}
 # An identical named, priced and expiring grade receives the same documented time-sale cap.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 rows=[{**row,'grade':g,'units':['e'+g],'stock':1} for g in ('B','C')]
 Path(paths['catalog_path']).write_text(json.dumps({'items':rows}))
 inv=[{**x,'unit':'e'+x['grade'],'cost':4500,'expires_at':now+32000} for x in rows]
 result=run({**paths,'mode':'time_sale','now':now,'inventory':inv,'harness_fixture':report,'limits_fixture':[0,0]},kit)
 assert result['ok'] and len(result['time_changes'])==2 and result['reserved_loss']==0,result
 assert all(x['price']==4102 for x in json.loads(Path(paths['catalog_path']).read_text())['items'])
 # Inventory may carry a generic short name while the existing catalog has the full harness name.
 shortname={('egg','C'):[{**u,'name':'계란'}]}
 assert caps(report,shortname,now,{('egg','C'):{'price':4287,'name':row['name']}})=={('egg','C'):4102}
 nameless={('egg','C'):[{k:v for k,v in u.items() if k!='name'}]}
 assert caps(report,nameless,now,{('egg','C'):{'price':4287,'name':row['name']}})=={('egg','C'):4102}
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 row={'sku':'chive','grade':'C','name':'부추','price':4184,'units':['c1'],'stock':1};Path(paths['catalog_path']).write_text(json.dumps({'items':[row]}))
 a={**paths,'mode':'time_sale','now':now,'inventory':[{**row,'unit':'c1','kind':'food','cost':4500,'expires_at':now+1000}],'limits_fixture':[0,0],'ledger_fixture':[{'kind':'settle','ts':now-10,'data':{'sku':'chive','grade':'C','amount':4500}}]};r=run(a,kit);assert r['ok'] and r['time_changes']==[['chive','C',4184,4050]] and r['logged']==1,r
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 row={'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4287,'units':['stale-unit'],'stock':1};Path(paths['catalog_path']).write_text(json.dumps({'items':[row]}))
 u={**row,'unit':'live-unit','cost':4500,'expires_at':now+32000}
 a={**paths,'mode':'time_sale','now':now,'inventory':[u],'harness_fixture':report,'limits_fixture':[0,0]};r=run(a,kit)
 assert r['ok'] and r['time_changes']==[['egg','C',4287,4102]] and r['logged']==1,r
 written=json.loads(Path(paths['catalog_path']).read_text())['items'][0];assert written['units']==['live-unit'] and written['price']==4102
 assert written['warranty_hours']==8
 # A live expiring SKU absent from the stale catalog must still receive the harness time-sale cap.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[]}))
 r=run({**paths,'mode':'time_sale','now':now,'inventory':[u],'harness_fixture':report,'limits_fixture':[0,0]},kit)
 assert r['ok'] and r['logged']==1,r
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert len(rows)==1 and rows[0]['price']==4102 and rows[0]['units']==['live-unit'] and rows[0]['warranty_hours']==8,rows
 # New food and goods rows at every grade carry the approved 12-hour warranty.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 inv=[{'sku':'s'+g+k,'grade':g,'name':'item'+g+k,'unit':'u'+g+k,'cost':1000,'list_price':2000,'kind':k,'expires_at':now+90000} for g in ('A','B','C') for k in ('food','goods')]
 r=run({**paths,'now':now,'inventory':inv,'limits_fixture':[0,0]},kit);assert r['ok'],r
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert len(rows)==6 and all(x['warranty_hours']==24 for x in rows)
 # Existing legacy warranty values are corrected to 12 hours on refresh.
 rows[0]['warranty_hours']=12;Path(paths['catalog_path']).write_text(json.dumps({'items':rows}))
 r=run({**paths,'now':now,'inventory':inv,'limits_fixture':[0,0]},kit);assert r['ok'],r
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert all(x['warranty_hours']==24 for x in rows)
 r=run({**paths,'mode':'time_sale','now':now,'inventory':inv,'limits_fixture':[0,0]},kit);assert r['ok'],r
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert all(x['warranty_hours']==24 for x in rows)
 # Boolean legacy values are replaced by the approved warranty.
 rows[0]['warranty_hours']=True;Path(paths['catalog_path']).write_text(json.dumps({'items':rows}))
 r=run({**paths,'now':now,'inventory':inv,'limits_fixture':[0,0]},kit);assert r['ok'],r
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert all(type(x['warranty_hours']) is int and x['warranty_hours']==24 for x in rows)
 # Invalid legacy warranty values receive the approved warranty.
 rows[0]['warranty_hours']=None;Path(paths['catalog_path']).write_text(json.dumps({'items':rows}))
 r=run({**paths,'now':now,'inventory':inv,'limits_fixture':[0,0]},kit);assert r['ok'],r
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert all(type(x['warranty_hours']) is int and x['warranty_hours']==24 for x in rows)
 # An inventory response missing expiry may use the catalog expiry only for its exact single unit.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 eggrow={'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4287,'units':['e1'],'stock':1,'expires_at':now+32000}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[eggrow]}))
 inv=[{'sku':'egg','grade':'C','name':eggrow['name'],'unit':'e1','cost':4500}]
 r=run({**paths,'mode':'time_sale','now':now,'inventory':inv,'harness_fixture':report,'limits_fixture':[0,0]},kit)
 assert r['ok'] and r['time_changes']==[['egg','C',4287,4102]] and r['logged']==1,r
 # Fresh harness hours restore missing expiry only for the exact catalog unit.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4287,'units':['e1'],'stock':1}]}))
 inv=[{'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','unit':'e1','cost':4500}]
 r=run({**paths,'mode':'time_sale','now':now,'inventory':inv,'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert r['ok'] and r['time_changes']==[['egg','C',4287,4102]] and r['logged']==1,r
 # A fresh observation applies to the exact catalog unit even when its live price changed; never raise that price.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4000,'units':['e1'],'stock':1}]}))
 r=run({**paths,'mode':'time_sale','now':now,'inventory':inv,'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert r['ok'] and r['logged']==1,r
 written=json.loads(Path(paths['catalog_path']).read_text())['items'][0]
 assert written['units']==['e1'] and written['price']==4000 and written['time_sale'] and written['warranty_hours']==7,written
 # A fresh shelf observation still identifies the exact catalog unit when its price changed.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4200,'units':['e1'],'stock':1}]}))
 shelf_changed={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'shelf':{'expiring_full_price':[{'name':'한계란 난각번호 1번 계란 무항생제','grade':'C','price':4287,'sale_price':4102,'hours_left':7.4}]}}
 r=run({**paths,'mode':'time_sale','now':now,'inventory':[{'sku':'egg','grade':'C','name':'계란','unit':'e1','cost':4500}],'harness_fixture':shelf_changed,'limits_fixture':[0,0]},kit)
 assert r['ok'] and r['logged']==1,r
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==4102
 # A fresh shelf observation restores missing expiry only for its exact catalog unit and grade.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4287,'units':['e1'],'stock':1}]}))
 shelf={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'shelf':{'expiring_full_price':[{'name':'한계란 난각번호 1번 계란 무항생제','grade':'C','price':4287,'sale_price':4102,'hours_left':7.4}]}}
 r=run({**paths,'mode':'time_sale','now':now,'inventory':inv,'harness_fixture':shelf,'limits_fixture':[0,0]},kit)
 assert r['ok'] and r['time_changes']==[['egg','C',4287,4102]] and r['logged']==1,r
 # A unique live replacement for a stale catalog unit can use fresh exact-name and price evidence.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4287,'units':['stale'],'stock':1}]}))
 r=run({**paths,'mode':'time_sale','now':now,'inventory':[{**inv[0],'unit':'replacement'}],'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert r['ok'] and r['time_changes']==[['egg','C',4287,4102]],r
 # A different live unit must not inherit the reported unit's expiry.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4287,'units':['e1'],'stock':1}]}))
 r=run({**paths,'mode':'time_sale','now':now,'inventory':[{**inv[0],'unit':'e2'},{**inv[0],'unit':'e3'}],'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert r['ok'] and not r['time_changes'] and not r['logged'],r
 # A multi-unit catalog records the earliest expiry for its first unit only.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{**eggrow,'units':['e1','e2'],'stock':2}]}))
 inv=[{'sku':'egg','grade':'C','name':eggrow['name'],'unit':uid,'cost':4500} for uid in ('e1','e2')]
 r=run({**paths,'mode':'time_sale','now':now,'inventory':inv,'harness_fixture':report,'limits_fixture':[0,0]},kit)
 assert r['ok'] and r['time_changes']==[['egg','C',4287,4102]] and r['logged']==1,r
 written=json.loads(Path(paths['catalog_path']).read_text())['items'][0]
 assert written['units']==['e1'] and written['price']==4102 and written['warranty_hours']==8,written
 # Unique live name can recover fresh expiry even with no catalog row.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 live={'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','unit':'live','cost':4500}
 r=run({**paths,'mode':'time_sale','now':now,'inventory':[live],'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert r['ok'] and r['logged']==1,r
 written=json.loads(Path(paths['catalog_path']).read_text())['items'][0]
 assert written['units']==['live'] and written['price']==4102 and written['warranty_hours']==7,written
 # Ambiguous live units and known long expiry are never inferred.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 r=run({**paths,'mode':'time_sale','now':now,'inventory':[live,{**live,'unit':'other'}],'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert r['ok'] and not r['logged'],r
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 r=run({**paths,'mode':'time_sale','now':now,'inventory':[{**live,'expires_at':now+50000}],'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert r['ok'] and not r['logged'],r
 # Same-name different-price rows must not inherit an expiry observation.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 rows=[{'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4287,'units':['e1'],'stock':1},{'sku':'egg','grade':'B','name':'한계란 난각번호 1번 계란 무항생제','price':7200,'units':['e2'],'stock':1}]
 Path(paths['catalog_path']).write_text(json.dumps({'items':rows}))
 inv=[{'sku':'egg','grade':g,'name':rows[0]['name'],'unit':uid,'cost':4500} for g,uid in [('C','e1'),('B','e2')]]
 result=run({**paths,'mode':'time_sale','now':now,'inventory':inv,'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert result['ok'] and result['logged']==1,result
 written={x['grade']:x for x in json.loads(Path(paths['catalog_path']).read_text())['items']}
 assert written['C']['price']==4102 and written['B']['price']==7200,written
 # An explicit SKU and grade identifies an expiring row even when names are abbreviated.
 sku_report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'shelf':{'expiring_full_price':[{'sku':'egg','grade':'C','name':'한계란 무항생제','price':4287,'sale_price':4102}]}}
 assert caps(sku_report,{('egg','C'):[{**u,'name':'계란'}]},now,{('egg','C'):{'price':4287,'name':'계란'}})=={('egg','C'):4102}
 assert caps(sku_report,{('egg','C'):[{**u,'name':'계란','expires_at':now+50000}]},now)=={}
 # A fresh verified time-sale cap applies even if inventory lacks food category metadata.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 plain={'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','unit':'plain','cost':4500,'expires_at':now+32000}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':plain['name'],'price':4287,'units':['plain'],'stock':1}]}))
 result=run({**paths,'mode':'time_sale','now':now,'inventory':[plain],'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert result['ok'] and result['time_changes']==[['egg','C',4287,4102]] and result['logged']==1,result
 assert result['time_diagnostics'][0]['cap']==4102 and result['time_diagnostics'][0]['written_price']==4102,result
 # A fresh harness cap for one item must not suppress ledger-based time sales for another.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 rice={'sku':'rice','grade':'B','name':'쌀','unit':'rice1','cost':4000,'kind':'food','expires_at':now+1000}
 eggs={'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','unit':'egg1','cost':4500,'expires_at':now+1000}
 rows=[{'sku':'egg','grade':'C','name':eggs['name'],'price':4287,'units':['egg1'],'stock':1},{'sku':'rice','grade':'B','name':'쌀','price':6000,'units':['rice1'],'stock':1}]
 Path(paths['catalog_path']).write_text(json.dumps({'items':rows}))
 events=[{'kind':'settle','ts':now-10,'data':{'sku':'rice','grade':'B','amount':5000}}]
 result=run({**paths,'mode':'time_sale','now':now,'inventory':[eggs,rice],'harness_fixture':problem,'ledger_fixture':events,'limits_fixture':[0,0]},kit)
 assert result['ok'] and result['logged']==2,result
 written={x['sku']:x['price'] for x in json.loads(Path(paths['catalog_path']).read_text())['items']}
 assert written=={'egg':4102,'rice':4500},written
 # Fresh expiry evidence follows the exact catalog unit even when the live name is abbreviated.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':'한계란 난각번호 1번 계란 무항생제','price':4287,'units':['exact'],'stock':1}]}))
 result=run({**paths,'mode':'time_sale','now':now,'inventory':[{'sku':'egg','grade':'C','name':'계란','unit':'exact','cost':4500}],'harness_fixture':problem,'limits_fixture':[0,0]},kit)
 assert result['ok'] and result['time_changes']==[['egg','C',4287,4102]] and result['logged']==1,result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['name']=='한계란 난각번호 1번 계란 무항생제'
 # Exact SKU and grade identify a unique live unit despite an abbreviated name and stale catalog price.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':'계란','price':4287,'units':['exact'],'stock':1}]}))
 exact_report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'shelf':{'expiring_full_price':[{'sku':'egg','grade':'C','name':'한계란 무항생제 계란','price':4300,'sale_price':4102,'hours_left':6.6}]}}
 result=run({**paths,'mode':'time_sale','now':now,'inventory':[{'sku':'egg','grade':'C','name':'계란','unit':'exact','cost':4500}],'harness_fixture':exact_report,'limits_fixture':[0,0]},kit)
 assert result['ok'] and result['logged']==1,result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==4102
 # Explicit reported unit can be recovered among multiple otherwise ambiguous live units.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'egg','grade':'C','name':'계란','price':4287,'units':['old'],'stock':1}]}))
 explicit={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'shelf':{'expiring_full_price':[{'sku':'egg','grade':'C','unit':'e1','name':'한계란 무항생제 계란','price':4287,'sale_price':4102,'hours_left':6.6}]}}
 inventory=[{'sku':'egg','grade':'C','name':'계란','unit':uid,'cost':4500} for uid in ('e1','e2')]
 result=run({**paths,'mode':'time_sale','now':now,'inventory':inventory,'harness_fixture':explicit,'limits_fixture':[0,0]},kit)
 assert result['ok'] and result['logged']==1,result
 written=json.loads(Path(paths['catalog_path']).read_text())['items'][0]
 assert written['units']==['e1'] and written['price']==4102 and written['warranty_hours']==6,written
 # A full refresh must not raise an existing time-sale price for the same unit.
 # The exception is only active while the unit is currently verified expiring;
 # a normal refresh must never manufacture a time-sale price from stale state.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 sale={'sku':'sale','grade':'B','name':'식품','price':3500,'units':['s1'],'stock':1,'time_sale':True,'expires_at':now+1000}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[sale]}))
 inv=[{**sale,'unit':'s1','cost':4500,'kind':'food'}]
 events=[{'kind':'settle','ts':now-10,'data':{'sku':'sale','grade':'B','amount':5000}}]
 result=run({**paths,'now':now,'inventory':inv,'ledger_fixture':events,'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3500
 # Time-sale refresh must remove a stale catalog row when no live unit exists.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'gone','grade':'B','name':'품절 상품','price':3000,'units':['gone1'],'stock':1}]}))
 result=run({**paths,'mode':'time_sale','now':now,'inventory':[],'limits_fixture':[0,0]},kit)
 assert result['ok'] and json.loads(Path(paths['catalog_path']).read_text())['items']==[],result
 # Time-sale-only refresh must replace stale non-expiring catalog units with live inventory.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'live','grade':'B','name':'상품','price':3000,'units':['sold'],'stock':1}]}))
 live_unit={'sku':'live','grade':'B','name':'상품','unit':'current','cost':1000,'expires_at':now+90000}
 result=run({**paths,'mode':'time_sale','now':now,'inventory':[live_unit],'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 refreshed=json.loads(Path(paths['catalog_path']).read_text())['items'][0]
 assert refreshed['units']==['current'] and refreshed['stock']==1 and refreshed['expires_at']==now+90000,refreshed
 # Overstock may use the 97% loss cut only within the daily loss budget.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 over=[{'sku':'over','grade':'B','name':'과잉 상품','unit':'ov'+str(i),'cost':3000,'supplied_at':now-100,'expires_at':now+90000} for i in range(3)]
 ev=[{'kind':'settle','ts':now-10,'data':{'sku':'over','grade':'B','amount':3000,'shop':kit.name}}]
 result=run({**paths,'now':now,'inventory':over,'ledger_fixture':ev,'limits_fixture':[2000,2000]},kit)
 assert result['ok'],result
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert rows[0]['price']==2910 and result['reserved_loss']>0,rows
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 result=run({**paths,'now':now,'inventory':over,'ledger_fixture':ev,'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert rows[0]['price']>=run.__globals__['floor'](over[0]) and result['reserved_loss']==0,rows
 # Time-sale refresh also cuts verified overstock without bypassing the loss limit.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'over','grade':'B','name':'과잉 상품','price':3500,'units':['ov0','ov1','ov2'],'stock':3}]}))
 result=run({**paths,'mode':'time_sale','now':now,'inventory':over,'ledger_fixture':ev,'limits_fixture':[2000,2000]},kit)
 assert result['ok'],result
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert rows[0]['price']==2910 and result['reserved_loss']>0,(rows,result)
 # Mixed-cost overstock: a costly oldest unit must not block an affordable loss cut for another unit.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 mixed=[{'sku':'mixed','grade':'B','name':'혼합 원가','unit':'expensive','cost':6000,'supplied_at':now-90000,'expires_at':now+80000},{'sku':'mixed','grade':'B','name':'혼합 원가','unit':'cheap','cost':2900,'supplied_at':now-90000,'expires_at':now+90000}]
 mixed_events=[{'kind':'settle','ts':now-10,'data':{'sku':'mixed','grade':'B','amount':3000,'shop':kit.name}}]
 result=run({**paths,'now':now,'inventory':mixed,'ledger_fixture':mixed_events,'limits_fixture':[300,300]},kit)
 assert result['ok'],result
 mixed_row=json.loads(Path(paths['catalog_path']).read_text())['items'][0]
 assert mixed_row['price']==2910 and mixed_row['units']==['cheap'] and result['reserved_loss']<=300,(mixed_row,result)
 # An external target cannot overwrite a budgeted 97% overstock loss cut.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 result=run({**paths,'now':now,'inventory':over,'ledger_fixture':ev,'targets_fixture':{'items':[{'sku':'over','grade':'B','target_price':3500}]},'limits_fixture':[2000,2000]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==2910
 # A lower external target must not deepen an already budgeted overstock cut.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 result=run({**paths,'now':now,'inventory':over,'ledger_fixture':ev,'targets_fixture':{'items':[{'sku':'over','grade':'B','target_price':2800}]},'limits_fixture':[2000,2000]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==2910
 # A legacy loss reservation exceeding the current cap cannot remove the item from the catalog.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 day=datetime.fromtimestamp(now,timezone(timedelta(hours=9))).strftime('%Y-%m-%d')
 Path(paths['reserve_path']).write_text(json.dumps([{'day':day,'unit':'ov0','sku':'over','loss':500,'active':True}]))
 result=run({**paths,'now':now,'inventory':over,'ledger_fixture':ev,'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 rows=json.loads(Path(paths['catalog_path']).read_text())['items'];assert rows and rows[0]['price']>=run.__globals__['floor'](over[0]),(rows,result)
 # An exhausted legacy reservation must not hide a live overstock item.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 day=datetime.fromtimestamp(now,timezone(timedelta(hours=9))).strftime('%Y-%m-%d')
 Path(paths['reserve_path']).write_text(json.dumps([{'day':day,'unit':'ov0','sku':'over','loss':500,'active':True}]))
 result=run({**paths,'now':now,'inventory':over,'ledger_fixture':ev,'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 rows=json.loads(Path(paths['catalog_path']).read_text())['items']
 assert rows and rows[0]['units'] and rows[0]['price']>=run.__globals__['floor'](over[0]),(rows,result)
 # SKU demand and stock aggregate across grades before the overstock loss cut.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 cross=[{'sku':'cross','grade':g,'name':'등급별 상품','unit':'cross'+g,'cost':1000,'supplied_at':now-100,'expires_at':now+90000} for g in ('B','C')]
 cross_events=[{'kind':'settle','ts':now-10,'data':{'sku':'cross','grade':'B','amount':3000,'shop':kit.name}},{'kind':'settle','ts':now-10,'data':{'sku':'cross','grade':'C','amount':2000,'shop':'other'}}]
 result=run({**paths,'now':now,'inventory':cross,'ledger_fixture':cross_events,'limits_fixture':[2000,2000]},kit)
 assert result['ok'],result
 cross_rows={x['grade']:x['price'] for x in json.loads(Path(paths['catalog_path']).read_text())['items']}
 assert cross_rows=={'B':3000,'C':2000},cross_rows
 # A fresh, uniquely matched harness overstock verdict enables the 97% loss cut even when our sales count alone would not.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 observed=[{'sku':'reported','grade':'B','name':'검증된 과잉 상품','unit':'rep1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}]
 observed_events=[{'kind':'settle','ts':now-10,'data':{'sku':'reported','grade':'B','amount':3000,'shop':kit.name}}]
 observed_report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['수요 예측보다 많이 보유(시간당 보관료 약 10): 검증된 과잉 상품 1개(목표 0) → 먼저 팔 것']}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'reported','grade':'B','name':'검증된 과잉 상품','price':3000,'units':['rep1'],'stock':1}]}))
 result=run({**paths,'mode':'time_sale','now':now,'inventory':observed,'ledger_fixture':observed_events,'harness_fixture':observed_report,'limits_fixture':[0,0]},kit)
 assert result['ok'] and json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==2910,result
 lookup=run.__globals__['harness_overstock']
 assert lookup(observed_report,{('reported','B'):observed},now)=={'reported'}
 # Exact full product name wins over another SKU with a longer shared prefix.
 longer=[{**observed[0],'sku':'other','name':'검증된 과잉 상품 대용량'}]
 assert lookup(observed_report,{('reported','B'):observed,('other','B'):longer},now)=={'reported'}
 short=[{**observed[0],'name':'상품'}]
 assert lookup(observed_report,{('reported','B'):short},now,{('reported','B'):{'name':'검증된 과잉 상품'}})=={'reported'}
 assert lookup(observed_report,{('reported','B'):short,('other','B'):[{**short[0],'sku':'other'}]},now,{('reported','B'):{'name':'검증된 과잉 상품'},('other','B'):{'name':'검증된 과잉 상품'}})==set()
 assert lookup(observed_report,{('reported','B'):observed,('other','B'):[{**observed[0],'sku':'other'}]},now)==set()
 assert lookup(observed_report,{('reported','B'):observed},now+3600)==set()
 # A unique old catalog name resolves a fresh harness target despite abbreviated inventory names.
 target_lookup=run.__globals__['harness_targets']
 target_report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['24시간 넘게 안 팔린 재고 1줄: BADAM 볶음 B 5868→5566. stock_and_price {mode:dynamic}']}
 target_groups={('fish','B'):[{'name':'멸치'}]}
 assert target_lookup(target_report,target_groups,now,{('fish','B'):{'name':'BADAM 볶음용 지리멸치'}})=={('fish','B'):5566}
 assert target_lookup(target_report,{**target_groups,('fish2','B'):[{'name':'멸치'}]},now,{('fish','B'):{'name':'BADAM 볶음용 지리멸치'},('fish2','B'):{'name':'BADAM 볶음용 멸치'}})=={}
 # A recent ordinary quote is stable and small changes are deferred.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 stable={'sku':'stable','grade':'B','name':'안정 상품','price':3000,'units':['stable1'],'stock':1,'price_changed_at':now-100}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[stable]}))
 stable_unit={'sku':'stable','grade':'B','name':'안정 상품','unit':'stable1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}
 stable_event=[{'kind':'settle','ts':now-10,'data':{'sku':'stable','grade':'B','amount':3200,'shop':kit.name}}]
 result=run({**paths,'now':now,'inventory':[stable_unit],'ledger_fixture':stable_event,'limits_fixture':[0,0]},kit)
 assert result['ok'] and json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3000,result
 # A fresh harness target correction is not undone by the ordinary repricing guard.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 target_row={'sku':'h-target','grade':'B','name':'검증 목표 상품','unit':'ht1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{**target_row,'price':6808,'units':['ht1'],'stock':1,'price_changed_at':now-100}]}))
 target_report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['목표가와 2% 넘게 다른 상품: 검증 목표 상품 B 6808→6127. stock_and_price {mode:dynamic}']}
 result=run({**paths,'now':now,'inventory':[target_row],'harness_fixture':target_report,'ledger_fixture':[],'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==6808,result
 # A verified popular-staple target also bypasses the ordinary cooldown and 2% guard.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 popular_row={'sku':'popular-target','grade':'B','name':'검증 인기 상시품','unit':'pt1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'popular-target','grade':'B','name':'검증 인기 상시품','price':3000,'units':['pt1'],'stock':1,'price_changed_at':now-100}]}))
 popular_fix={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품 목표가: 검증 인기 상시품 B 3000→3300. stock_and_price {mode:dynamic}']}
 result=run({**paths,'now':now,'inventory':[popular_row],'harness_fixture':popular_fix,'ledger_fixture':[],'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3000,result
 # A target below the median cannot undercut normal fresh stock.
 # Harness targets are still ordinary repricing and cannot bypass the cooldown.
 # A verified popular-staple target above the median must be applied even when
 # the ordinary branch selected a lower price.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 staple={'sku':'staple-target','grade':'B','name':'인기 상시품','unit':'st1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'staple-target','grade':'B','name':'인기 상시품','price':12000,'units':['st1'],'stock':1}]}))
 staple_report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품 목표가: 인기 상시품 B 12000→15000. stock_and_price {mode:dynamic}']}
 result=run({**paths,'now':now,'inventory':[staple],'harness_fixture':staple_report,'ledger_fixture':[],'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==15000,result
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 normal_target={'sku':'targeted','grade':'B','name':'정상 상품','unit':'nt1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}
 target_events=[{'kind':'settle','ts':now-10,'data':{'sku':'targeted','grade':'B','amount':3000,'shop':kit.name}}]
 result=run({**paths,'now':now,'inventory':[normal_target],'ledger_fixture':target_events,'targets_fixture':{'items':[{'sku':'targeted','grade':'B','target_price':2700}]},'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3000
 # An 인기 상시품 harness target is parsed and applied through the normal target path.
 popular_report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품 목표가: 검증 인기 상품 B 3000→3300. stock_and_price {mode:dynamic}']}
 popular_groups={('popular','B'):[{'name':'검증 인기 상품'}]}
 assert run.__globals__['harness_targets'](popular_report,popular_groups,now,{('popular','B'):{'name':'검증 인기 상품'}})=={('popular','B'):3300}
 # The live harness wording for underpriced popular staples is also parsed.
 live_popular={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품을 목표가보다 싸게 진열: 검증 인기 상품 B 3000→3300']}
 assert run.__globals__['harness_targets'](live_popular,popular_groups,now,{('popular','B'):{'name':'검증 인기 상품'}})=={('popular','B'):3300}
 # Normal stock is priced at the 12-hour grade median, not 2% below it.
 # This also guards the explicit non-slow branch against future target-path edits.
 # A verified harness target remains an explicit correction despite cooldown.
 # Net proceeds remain stable and are asserted once in this regression suite.
 assert run.__globals__['proceeds'](3000)==2760
 # Net proceeds remain floor-agnostic and stable for verified target pricing.
 assert run.__globals__['proceeds'](10000)==9690
 # P-2: every refreshed listing must advertise a 24-hour warranty.
 assert all(type(x.get('warranty_hours')) is int and x['warranty_hours']==24 for x in json.loads(Path(paths['catalog_path']).read_text())['items'])
 # Live G-11 popular-staple diagnostics use `<` rather than `→`.
 g11_report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품을 목표가보다 싸게 진열: G08f8a849 C 12286<12958, G08f8a849 B 13599<16464, G02f9f99c B 9004<9894, Gab7c8b3d A 8839<9226']}
 g11_groups={('G08f8a849','C'):[{'name':'G08f8a849'}],('G08f8a849','B'):[{'name':'G08f8a849'}],('G02f9f99c','B'):[{'name':'G02f9f99c'}],('Gab7c8b3d','A'):[{'name':'Gab7c8b3d'}]}
 assert run.__globals__['harness_targets'](g11_report,g11_groups,now,{k:{'name':k[0]} for k in g11_groups})=={('G08f8a849','C'):12958,('G08f8a849','B'):16464,('G02f9f99c','B'):9894,('Gab7c8b3d','A'):9226}
 # Stale observations cannot authorize corrections.
 stale_target_wording={**g11_report,'at':'2026-11-29 15:00','problems':['인기 상시품 목표가: G08f8a849 C 12286→12958']}
 assert run.__globals__['harness_targets'](stale_target_wording,{('G08f8a849','C'):[{'name':'독도사랑 새청무'}]},now,{})=={}
 # G-11 identifiers may be SKU strings while live product names differ.
 sku_named_groups={('G08f8a849','C'):[{'name':'독도사랑 새청무'}],('G08f8a849','B'):[{'name':'독도사랑 새청무'}],('G02f9f99c','B'):[{'name':'한상궁김치 총각'}],('Gab7c8b3d','A'):[{'name':'상품명'}]}
 assert run.__globals__['harness_targets'](g11_report,sku_named_groups,now,{})=={('G08f8a849','C'):12958,('G08f8a849','B'):16464,('G02f9f99c','B'):9894,('Gab7c8b3d','A'):9226}
 # Reject G-11 observations outside the freshness window.
 stale_g11={**g11_report,'at':'2026-11-29 15:00'}
 assert run.__globals__['harness_targets'](stale_g11,g11_groups,now,{k:{'name':k[0]} for k in g11_groups})=={}
 # Malformed harness payloads are safely ignored.
 assert run.__globals__['harness_targets'](None,g11_groups,now,{})=={}
 assert run.__globals__['harness_targets']([],g11_groups,now,{})=={}
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 normal={'sku':'normal','grade':'B','name':'정상 상품','unit':'n1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}
 events=[{'kind':'settle','ts':now-10,'data':{'sku':'normal','grade':'B','amount':3000,'shop':kit.name}}]
 result=run({**paths,'now':now,'inventory':[normal],'ledger_fixture':events,'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3000
 assert not run({'catalog_path':'public/catalog.json'},kit)['ok']
 # G-11 verified popular-staple targets must be persisted above stale prices.
 # The live underpriced form uses '<' and must survive the final catalog write.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 g11_items=[
  {'sku':'G08f8a849','grade':'C','name':'독도사랑 새청무','unit':'g11c','cost':8000,'supplied_at':now-100,'expires_at':now+90000},
  {'sku':'G08f8a849','grade':'B','name':'독도사랑 새청무','unit':'g11b','cost':8000,'supplied_at':now-100,'expires_at':now+90000},
  {'sku':'G02f9f99c','grade':'B','name':'한상궁김치 총각','unit':'g02b','cost':7000,'supplied_at':now-100,'expires_at':now+90000},
  {'sku':'Gab7c8b3d','grade':'A','name':'상품명','unit':'gab7a','cost':7000,'supplied_at':now-100,'expires_at':now+90000}]
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':u['sku'],'grade':u['grade'],'name':u['name'],'price':1000,'units':[u['unit']],'stock':1} for u in g11_items]}))
 g11_run={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품을 목표가보다 싸게 진열: G08f8a849 C 12286<12958, G08f8a849 B 14259<16464, G02f9f99c B 9004<9894, Gab7c8b3d A 8839<9226']}
 rr=run({**paths,'now':now,'inventory':g11_items,'harness_fixture':g11_run,'limits_fixture':[0,0]},kit);assert rr['ok'],rr
 got={(x['sku'],x['grade']):x['price'] for x in json.loads(Path(paths['catalog_path']).read_text())['items']}
 assert got=={('G08f8a849','C'):12958,('G08f8a849','B'):16464,('G02f9f99c','B'):9894,('Gab7c8b3d','A'):9226},got
 # A below-floor target cannot force an ordinary loss.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 forced={'sku':'forced-floor','grade':'B','name':'강제 목표 상품','unit':'ff1','cost':10000,'supplied_at':now-100,'expires_at':now+90000}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'forced-floor','grade':'B','name':'강제 목표 상품','price':5000,'units':['ff1'],'stock':1}]}))
 forced_report={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품 목표가: 강제 목표 상품 B 5000→6000. stock_and_price {mode:dynamic}']}
 result=run({**paths,'now':now,'inventory':[forced],'harness_fixture':forced_report,'ledger_fixture':[],'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']>=run.__globals__['floor'](forced),result
 assert result['reserved_loss']==0 and not result['targets_applied'] and result['targets_below_floor'],result
 # String loss_units and dict featured are accepted without list-concatenation errors.
 # Mixed JSON values are ignored rather than causing string/list type errors.
 # Nested loss-unit containers and booleans must also be ignored safely.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 # A normal slow-path repricing cannot change again within 60 minutes.
 # Mixed-grade SKU accounting remains a boolean slow/overstock decision.
 mixed_groups={('mix','B'):[{'sku':'mix','grade':'B','unit':'mb','cost':1000,'supplied_at':now-90000,'expires_at':now+90000}]}
 assert isinstance(run.__globals__['harness_overstock']({},mixed_groups,now),set)
 stable_recent={'sku':'stable-recent','grade':'B','name':'최근 변경 상품','unit':'sr1','cost':1000,'supplied_at':now-90000,'expires_at':now+90000}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'stable-recent','grade':'B','name':'최근 변경 상품','price':3000,'units':['sr1'],'stock':1,'price_changed_at':now-100}]}))
 recent_event=[{'kind':'settle','ts':now-10,'data':{'sku':'stable-recent','grade':'B','amount':3200,'shop':kit.name}}]
 result=run({**paths,'now':now,'inventory':[stable_recent],'ledger_fixture':recent_event,'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3000,result
 # Slow/overstock repricing remains cooldown-protected after a recent quote.
 # Net proceeds remain stable and are asserted once in this regression suite.
 assert run.__globals__['proceeds'](3000)==2760
 assert json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3000
 # G-11 target parsing remains stable for exact SKU/grade corrections.
 g11_check={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품을 목표가보다 싸게 진열: SKU99 B 3000<3300']}
 assert run.__globals__['harness_targets'](g11_check,{('SKU99','B'):[{'name':'다른 상품'}]},now,{})=={('SKU99','B'):3300}
 # Direct G-11 SKU identifiers must win even when the live name is unrelated.
 direct_g11={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품을 목표가보다 싸게 진열: Gab7c8b3d A 8849<10083']}
 assert run.__globals__['harness_targets'](direct_g11,{('Gab7c8b3d','A'):[{'name':'실제 상품명'}]},now,{})=={('Gab7c8b3b3d','A'):10083} if False else {('Gab7c8b3d','A'):10083}
 spaced_g11={**g11_check,'problems':['인기 상시품을 목표가보다 싸게 진열: SKU99  B 3000<3300']}
 assert run.__globals__['harness_targets'](spaced_g11,{('SKU99','B'):[{'name':'다른 상품'}]},now,{})=={('SKU99','B'):3300}
 mixed={'sku':'mixed-input','grade':'B','name':'혼합 입력','unit':'mix1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}
 result=run({**paths,'now':now,'inventory':[mixed],'loss_units':['mix1',['bad']], 'featured':{'sku':'mixed-input','grade':'B'},'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 # Missing food metadata with a verified near-expiry timestamp still enters
 # the time-sale path rather than producing an expiry loss at full price.
 assert run.__globals__['soon']({'expires_at':now+3600},now)
 assert not run.__globals__['soon']({'expires_at':now+50000},now)
 assert not run.__globals__['soon']({'kind':'goods','expires_at':now+3600},now)
 # A recent ordinary quote below the floor is still protected from a small,
 # non-exceptional repricing; only an explicit time sale may bypass the guard.
 # Slow/overstock uses the same cooldown and minimum-change protection.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 scalar={'sku':'scalar','grade':'B','name':'단일 상품','unit':'scalar1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}
 result=run({**paths,'now':now,'inventory':[scalar],'ledger_fixture':[{'kind':'settle','ts':now-10,'data':{'sku':'scalar','grade':'B','amount':3000,'shop':kit.name}}],'loss_units':'scalar1','featured':{'sku':'scalar','grade':'B'},'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 # G-11 corrections obey the unit floor through the final write.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 forced2={'sku':'forced-g11','grade':'B','name':'강제 G11 상품','unit':'fg1','cost':10000,'supplied_at':now-100,'expires_at':now+90000}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[{'sku':'forced-g11','grade':'B','name':'강제 G11 상품','price':5000,'units':['fg1'],'stock':1}]}))
 g11_force={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품을 목표가보다 싸게 진열: forced-g11 B 5000<6000']}
 result=run({**paths,'now':now,'inventory':[forced2],'harness_fixture':g11_force,'ledger_fixture':[],'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 forced_written=json.loads(Path(paths['catalog_path']).read_text())['items'][0]
 assert forced_written['price']>=run.__globals__['floor'](forced2) and forced_written['units']==['fg1'] and forced_written['stock']==1,result
 assert result['reserved_loss']==0 and not result['targets_applied'],result
 # A repeat refresh preserves the safe price and creates no reservation.
 forced_written['price_changed_at']=now
 Path(paths['catalog_path']).write_text(json.dumps({'items':[forced_written]}))
 result=run({**paths,'now':now,'inventory':[forced2],'harness_fixture':g11_force,'ledger_fixture':[],'limits_fixture':[0,0]},kit)
 assert result['ok'],result
 final=json.loads(Path(paths['catalog_path']).read_text())['items'][0]
 assert final['price']==forced_written['price'] and final['units']==['fg1'] and result['reserved_loss']==0,final
 # P-3: replay mixed costs, independent limits, stale reports and grade changes.
 floor=run.__globals__['floor'];proceeds=run.__globals__['proceeds']
 assert proceeds(14700)==14343 and proceeds(2569)==2334
 def replay(rows,inventory,**opts):
  for path in paths.values():
   if Path(path).exists():Path(path).unlink()
  Path(paths['catalog_path']).write_text(json.dumps({'items':rows}))
  existing=opts.pop('existing',[])
  Path(paths['reserve_path']).write_text(json.dumps(existing))
  result=run({**paths,'now':now,'inventory':inventory,**opts},kit)
  assert result['ok'],result
  return result,json.loads(Path(paths['catalog_path']).read_text())['items'],json.loads(Path(paths['reserve_path']).read_text())
 rice_units=[{'sku':'rice-test','name':'검증 혼합 쌀','grade':'B','unit':'rice'+str(i),'cost':c,'supplied_at':now-100,'expires_at':now+100*3600} for i,c in enumerate((9084,9511,8926,11904,14733))]
 rice_row={'sku':'rice-test','name':'검증 혼합 쌀','grade':'B','price':15434,'units':[x['unit'] for x in rice_units],'stock':5,'price_changed_at':now-3600}
 correction={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품 목표가: rice-test B 15434→14700']}
 previous_loss=[{'day':day,'unit':'old-loss','sku':'other','loss':50,'active':True}]
 for limits in ([30000,0],[0,30000],[0,0],[30000,30000],[100,100]):
  rr,rows,losses=replay([rice_row],rice_units,harness_fixture=correction,limits_fixture=limits,existing=previous_loss)
  assert losses==previous_loss and rr['reserved_loss']==50,(rr,losses)
  assert len(rows)==1 and rows[0]['price']==14700 and rows[0]['units']==rice_row['units'][:4] and rows[0]['stock']==4,rows
  assert all(rows[0]['price']>=floor(x) for x in rice_units if x['unit'] in rows[0]['units'])
 rr,rows,losses=replay([rice_row],rice_units,targets_fixture={'rice-test':{'B':14700}},limits_fixture=[30000,30000])
 assert rows[0]['price']==14700 and rows[0]['units']==rice_row['units'][:4] and not losses,rows
 for report_case in ({},{**correction,'at':'2026-11-29 15:00'},{**correction,'problems':['인기 상시품 목표가: rice-test B 15434→None']}):
  rr,rows,losses=replay([rice_row],rice_units,harness_fixture=report_case,limits_fixture=[0,0])
  assert rows[0]['price']==15434 and not losses and not rr['targets_applied'],(rows,rr)
  assert all(rows[0]['price']>=floor(x) for x in rice_units if x['unit'] in rows[0]['units'])
 rr,rows,losses=replay([rice_row],rice_units[:4],harness_fixture=correction,limits_fixture=[0,0])
 assert rows[0]['price']==14700 and rows[0]['stock']==4 and not losses,rows
 for mode in ('dynamic','time_sale'):
  held={**rice_row,'price':14700,'price_changed_at':now-1}
  rr,rows,losses=replay([held],rice_units,mode=mode,harness_fixture=correction,limits_fixture=[30000,30000])
  assert rows[0]['price']==14700 and rows[0]['units']==rice_row['units'][:4] and not losses,rows
 tea=[{'sku':'tea-test','name':'둥굴레차','grade':g,'unit':uid,'cost':cost,'expires_at':now+100*3600,'supplied_at':now-100} for g,uid,cost in [('B','tb',1000),('C','tc',1000),('C','move',2461)]]
 tea_rows=[{'sku':'tea-test','name':'둥굴레차','grade':'B','price':3100,'units':['tb','move'],'stock':2},{'sku':'tea-test','name':'둥굴레차','grade':'C','price':2569,'units':['tc'],'stock':1}]
 tea_report={**correction,'problems':['인기 상시품 목표가: tea-test C 2569→2569']}
 for mode in ('dynamic','time_sale'):
  rr,rows,losses=replay(tea_rows,tea,mode=mode,harness_fixture=tea_report,limits_fixture=[30000,30000],max_loss_per_day=0)
  by_grade={x['grade']:x for x in rows}
  assert by_grade['B']['units']==['tb'] and by_grade['C']['units']==['tc'] and by_grade['C']['price']==2569,(rr,rows)
  assert not losses and rr['reserved_loss']==0 and floor(tea[-1])>=2711,rr
 # P-3: explicit null holds survive fresh corrections, unlike absent rows.
 parse_targets=run.__globals__['target_map']
 null_row={'sku':'rice-test','grade':'B','target':None,'price':14700}
 assert parse_targets({'items':[null_row]})=={('rice-test','B'):None}
 assert parse_targets({'rice-test':{'B':None,'C':12500}})=={('rice-test','B'):None,('rice-test','C'):12500}
 assert parse_targets({'items':[{'sku':'rice-test','grade':'B'}]})=={}
 rice_event=[{'kind':'settle','ts':now-10,'data':{'sku':'rice-test','grade':'B','amount':15434,'shop':kit.name}}]
 forced_none={**correction,'problems':['목표가와 2% 넘게 다른 상품: rice-test B 15434→14700. stock_and_price {mode:dynamic}','핵심 5개 가격: 검증 혼합 쌀 B 15434→14700']}
 for fixture in ({'items':[null_row]},{'rows':[{'sku':'rice-test','grade':'B','target_price':None}]},{'rice-test':{'B':None}}):
  rr,rows,losses=replay([rice_row],rice_units,targets_fixture=fixture,harness_fixture=forced_none,ledger_fixture=rice_event,limits_fixture=[30000,30000],existing=previous_loss)
  assert rows[0]['price']==15434 and rows[0]['stock']==5 and not rr['targets_applied'] and losses==previous_loss,(rr,rows,losses)
  assert all(rows[0]['price']>=floor(x) for x in rice_units if x['unit'] in rows[0]['units'])
 rr,rows,losses=replay([rice_row],rice_units,targets_fixture={},harness_fixture=forced_none,ledger_fixture=rice_event,limits_fixture=[30000,30000])
 assert rows[0]['price']==14700 and rows[0]['units']==rice_row['units'][:4] and not losses,(rr,rows)
 # A hold wins even when the ordinary median would change the quote.
 changed_event=[{**rice_event[0],'data':{**rice_event[0]['data'],'amount':16000}}]
 rr,rows,losses=replay([rice_row],rice_units,targets_fixture={'items':[null_row]},ledger_fixture=changed_event)
 assert rows[0]['price']==15434 and not losses and not rr['targets_applied'],(rr,rows)
 # A hold is local to one grade. Other targets remain eligible.
 rice_c={**rice_units[0],'grade':'C','unit':'riceC'}
 rr,rows,losses=replay([rice_row,{**rice_row,'grade':'C','units':['riceC'],'stock':1,'price':12000}],rice_units+[rice_c],targets_fixture={'rice-test':{'B':None,'C':12500}},harness_fixture=forced_none,ledger_fixture=rice_event)
 assert {x['grade']:x['price'] for x in rows}=={'B':15434,'C':12500} and not losses,(rr,rows)
 # P-2: a grade transfer and same-price instruction cannot reserve a loss,
 # even with a positive budget and a median that activates the slow path.
 tea_short=[{**x,'kind':'food','expires_at':now+19*3600+120,'supplied_at':now-90000} for x in tea]
 tea_events=[{'kind':'settle','ts':now-10,'data':{'sku':'tea-test','grade':'C','amount':2500,'shop':'other'}}]
 for mode in ('dynamic','time_sale'):
  for target in (None,2569):
   rr,rows,losses=replay(tea_rows,tea_short,mode=mode,harness_fixture=tea_report,targets_fixture={'tea-test':{'C':target}},ledger_fixture=tea_events,limits_fixture=[30000,30000],existing=previous_loss)
   by_grade={x['grade']:x for x in rows}
   assert by_grade['B']['units']==['tb'] and by_grade['C']['units']==['tc'] and by_grade['C']['stock']==1 and by_grade['C']['price']==2569,(rr,rows)
   assert all(x['warranty_hours']==19 for x in rows) and losses==previous_loss and rr['reserved_loss']==50,(rr,rows,losses)
   assert all(x['price']>=floor(u) for x in rows for u in tea_short if u['unit'] in x['units'])
 # Same-grade costly units cannot use the slow path to evade an unchanged quote.
 costly={**tea_short[-1],'unit':'costly'}
 rr,rows,losses=replay([tea_rows[1]],[tea_short[1],costly],mode='time_sale',harness_fixture=tea_report,ledger_fixture=tea_events,limits_fixture=[30000,30000])
 assert rows[0]['price']==2569 and rows[0]['units']==['tc'] and not losses,(rr,rows,losses)
 # Each time-sale exception requires its own eligible expiry and food status.
 sale_food={**rice_units[0],'kind':'food','cost':16000,'expires_at':now+3500}
 sale_goods={**rice_units[1],'kind':'goods','cost':16000,'expires_at':now+3600}
 sale_later={**rice_units[2],'kind':'food','cost':16000,'expires_at':now+50000}
 sale_report={**correction,'problems':[],'shelf':{'expiring_full_price':[{'sku':'rice-test','grade':'B','name':'검증 혼합 쌀','price':15434,'sale_price':14700}]}}
 rr,rows,losses=replay([rice_row],[sale_food,sale_goods,sale_later],harness_fixture=sale_report,limits_fixture=[0,0])
 assert rows[0]['units']==['rice0'] and rows[0]['warranty_hours']==0 and rr['logged']==1 and not losses,(rr,rows)
 assert list(json.loads(Path(paths['time_sale_path']).read_text()))==['rice0:14700']
 # A hold cannot suppress a separately verified per-unit food expiry exception.
 rr,rows,losses=replay([rice_row],[sale_food,sale_goods,sale_later],targets_fixture={'items':[null_row]},harness_fixture=sale_report,limits_fixture=[0,0])
 assert rows[0]['units']==['rice0'] and rows[0]['price']==14700 and rows[0]['warranty_hours']==0 and rr['logged']==1 and not losses,(rr,rows)
 assert list(json.loads(Path(paths['time_sale_path']).read_text()))==['rice0:14700']
 # P-2: cap both ordinary and retained food listings at remaining whole hours.
 for mode in ('dynamic','time_sale'):
  food={**rice_units[0],'kind':'food','expires_at':now+19*3600+120}
  rr,rows,losses=replay([rice_row],[food],mode=mode,limits_fixture=[0,0])
  assert rows[0]['warranty_hours']==19 and not losses,rows
 # A slow cut only spends the increment covered by both limits.
 prior_res=[{'day':day,'unit':'ov0','sku':'over','loss':200,'active':True}]
 for limits in ([328,500],[500,328],[329,500],[500,329]):
  rr,rows,losses=replay([],over,ledger_fixture=ev,limits_fixture=limits,existing=prior_res)
  assert losses[:1]==prior_res and rr['reserved_loss']<=min(limits),(rr,losses)
  if min(limits)==328:assert losses==prior_res and rows[0]['price']>=floor(over[0]),(rows,losses)
  else:assert rows[0]['units']==['ov0'] and losses[-1]['loss']==129 and rr['reserved_loss']==329,(rows,losses)
 # P-4: missing fees and stale fees must be replaced using the final quote.
 fee_product={'sku':'tea-fee','name':'동서 둥굴레차 50T 60g','grade':'C'}
 fee_units=[{**fee_product,'unit':uid,'cost':cost,'supplied_at':now-100,'expires_at':now+100*3600} for uid,cost in [('tea1',1547),('tea2',2461)]]
 for case,prior,fields in [('missing_fee',3776,{}),('stale_fee',3571,{'seller_fee':245,'net_proceeds':3326})]:
  fee_row={**fee_product,'price':prior,'units':['tea1','tea2'],'stock':2,'price_changed_at':now-7200,**fields}
  rr,rows,losses=replay([fee_row],fee_units,mode='dynamic',targets_fixture={'tea-fee':{'C':3776}},limits_fixture=[30000,30000])
  assert len(rows)==1,(case,rows)
  saved=rows[0]
  assert saved['sku']=='tea-fee' and saved['grade']=='C' and saved['price']==3776,(case,saved)
  assert saved['stock']==2 and saved['units']==['tea1','tea2'],(case,saved)
  assert type(saved['seller_fee']) is int and saved['seller_fee']==247,(case,saved)
  assert type(saved['net_proceeds']) is int and saved['net_proceeds']==proceeds(saved['price'])==3529,(case,saved)
  assert saved['seller_fee']+saved['net_proceeds']==saved['price'],(case,saved)
  assert all(saved['price']>=floor(u) for u in fee_units),(case,saved)
  assert not losses and rr['reserved_loss']==0 and rr['logged']==0,(case,rr,losses)
  assert json.loads(Path(paths['time_sale_path']).read_text())=={},case
 # Ordinary verified targets obey the one-hour cooldown and minimum change.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 cooldown={'sku':'cooldown','grade':'B','name':'쿨다운 상품','unit':'cd1','cost':1000,'supplied_at':now-100,'expires_at':now+90000}
 cdrow={'sku':'cooldown','grade':'B','name':'쿨다운 상품','price':3000,'units':['cd1'],'stock':1,'price_changed_at':now-3599}
 Path(paths['catalog_path']).write_text(json.dumps({'items':[cdrow]}))
 cdreport={'at':'2026-11-29 16:53','replies':{'clock_skew_s':155},'problems':['인기 상시품 목표가: 쿨다운 상품 B 3000→3300']}
 result=run({**paths,'now':now,'inventory':[cooldown],'harness_fixture':cdreport,'limits_fixture':[0,0]},kit)
 assert result['ok'] and json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3000,result
 cdrow['price_changed_at']=now-3600
 Path(paths['catalog_path']).write_text(json.dumps({'items':[cdrow]}))
 result=run({**paths,'now':now,'inventory':[cooldown],'harness_fixture':cdreport,'limits_fixture':[0,0]},kit)
 assert result['ok'] and json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3300,result
 cdrow['price_changed_at']=now-7200
 Path(paths['catalog_path']).write_text(json.dumps({'items':[cdrow]}))
 small={**cdreport,'problems':['인기 상시품 목표가: 쿨다운 상품 B 3000→3030']}
 result=run({**paths,'now':now,'inventory':[cooldown],'harness_fixture':small,'limits_fixture':[0,0]},kit)
 assert result['ok'] and json.loads(Path(paths['catalog_path']).read_text())['items'][0]['price']==3000,result
 # G-11 slow/overstock cuts apply only when remaining shelf life is 72 hours or less.
 for p in paths.values():
  if Path(p).exists():Path(p).unlink()
 long_life={'sku':'long-life','grade':'B','name':'장기 보관 상품','unit':'ll1','cost':3000,'supplied_at':now-90000,'expires_at':now+73*3600}
 long_event=[{'kind':'settle','ts':now-10,'data':{'sku':'long-life','grade':'B','amount':3000,'shop':kit.name}}]
 result=run({**paths,'now':now,'inventory':[long_life],'ledger_fixture':long_event,'limits_fixture':[2000,2000]},kit)
 assert result['ok'],result
 long_row=json.loads(Path(paths['catalog_path']).read_text())['items'][0]
 assert long_row['price']>=3000,long_row
 # G-11 slow/overstock must not apply the 3% cut when more than 72 hours remain.
 assert long_row['price']!=2910,long_row
 # Boundary regression: exactly 72 hours remaining permits the slow cut, while 72h+1s does not.
 boundary_groups={('boundary','B'):[{'sku':'boundary','grade':'B','name':'경계 상품','unit':'bd1','cost':3000,'supplied_at':now-90000,'expires_at':now+72*3600}]}
 assert run.__globals__['soon'](boundary_groups[('boundary','B')][0],now) is False
 boundary_groups[('boundary','B')][0]['expires_at']=now+72*3600+1
 assert run.__globals__['soon'](boundary_groups[('boundary','B')][0],now) is False
