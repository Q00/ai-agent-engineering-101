import json
from pathlib import Path
from datetime import datetime,timezone,timedelta

def test(run,kit):
 base=Path('tmp/test/time_sale_v16');base.mkdir(parents=True,exist_ok=True);paths={k:str(base/f) for k,f in [('catalog_path','c'),('reserve_path','r'),('time_sale_path','t')]};now=datetime(2026,11,29,16,53,tzinfo=timezone(timedelta(hours=9))).timestamp()-155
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
 assert not run({'catalog_path':'public/catalog.json'},kit)['ok']