import json,tempfile
from pathlib import Path

def test(run,kit):
 root=Path('tmp/test');root.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(dir=root) as d:
  p=Path(d)/'catalog.json';q=Path(d)/'reserve.json';now=1795922500
  base={'kind':'food','grade':'B','expires_at':now+3600,'supplied_at':now-90000}
  inv=[dict(base,sku='egg',unit='egg1',cost=100),dict(base,sku='egg',unit='expired',cost=10,expires_at=now-1),dict(base,sku='fish',unit='fish1',cost=4200),dict(base,sku='rice',unit='rice1',expires_at=None,cost=100)]
  def sale(n,sku,price,ts,grade='B'):return {'seq':n,'kind':'settle','ts':ts,'round':4,'data':{'sku':sku,'grade':grade,'amount':price}}
  ledger=[sale(1,'egg',99999,now-43201),sale(2,'egg',4000,now-43000),sale(3,'egg',6000,now-100),sale(4,'egg',9000,now-100,'A'),sale(5,'fish',4000,now-100),sale(6,'rice',5000,now-321)]
  a={'catalog_path':str(p),'reserve_path':str(q),'inventory':inv,'ledger_fixture':ledger,'now':now,'page_size':2,'loss_units':['fish1'],'limits_fixture':[10,1000]}
  o=run(a,kit);assert o['ok'],o
  rows={x['sku']:x for x in json.loads(p.read_text())['items']}
  assert rows['egg']['price']==4500 and rows['egg']['units']==['egg1'],rows
  assert rows['rice']['price']==4850 and rows['fish']['price']>4000 and o['loss_reserved_today']==0,o
  assert o['ledger_entries']==5 and o['expiry_floor_blocks'][0]['target']==3600,o
  a['limits_fixture']=[1000,1000];o=run(a,kit);assert o['ok'],o
  rows={x['sku']:x for x in json.loads(p.read_text())['items']}
  assert rows['fish']['price']==3880 and len(o['new_loss_reservations'])==1,o
  again=run(a,kit);assert again['ok'] and not again['new_loss_reservations'] and again['loss_reserved_today']==o['loss_reserved_today'],again
