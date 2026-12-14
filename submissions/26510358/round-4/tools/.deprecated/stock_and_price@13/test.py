import json,uuid
from pathlib import Path

def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex
 a={'catalog_path':str(p/'catalog'),'reserve_path':str(p/'reserve'),'time_sale_path':str(p/'timesale'),'now':100000,'page_size':1,'limits_fixture':[0,0]}
 u={'sku':'G1','unit':'old','kind':'food','grade':'B','cost':5100,'expires_at':110000}
 a['inventory']=[u,dict(u,unit='later',expires_at=200000),dict(u,unit='sold',sold=True),dict(u,unit='nonfood',kind='goods'),dict(u,unit='expired',expires_at=99999),{'sku':'G2','unit':'new','kind':'goods','grade':'B','cost':5100}]
 a['ledger_fixture']=[{'seq':i,'ts':99900,'kind':'settle','data':{'sku':sku,'grade':'B','amount':4500}} for i,sku in [(1,'G1'),(2,'G2')]]
 r=run(a,kit);assert r['ok'],r
 rows=json.loads((p/'catalog').read_text())['items'];assert rows[0]['price']==4050 and rows[0]['units']==['old'] and rows[0]['time_sale'],rows
 assert rows[1]['price']>5100 and r['loss_reserved_today']==0 and r['time_sale_losses'][0].endswith('G1 1300'),r
 assert not run(a,kit)['time_sale_losses']
 bad=dict(a,catalog_path='public/catalog.json');assert not run(bad,kit)['ok']
 return True
