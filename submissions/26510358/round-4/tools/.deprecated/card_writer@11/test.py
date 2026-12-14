import json,uuid
from pathlib import Path

def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 u={'unit':'u','sku':'G1','grade':'B','kind':'food','expires_at':101000}
 x={'sku':'G1','grade':'B','name':'국산 쌀 2kg','price':900,'units':['u'],'time_sale':True}
 (p/'catalog').write_text(json.dumps({'items':[x,dict(x,sku='G2',name='비싼 상품',price=1200,units=['v'])]}))
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':{'units':[u,dict(u,unit='v',sku='G2')]},'forum_fixture':[],'benchmark_fixture':{'top15':[{'sku':'G1'}]}}
 a['ledger_fixture']=[{'ts':99900,'kind':'settle','data':{'sku':s,'grade':'B','amount':1000}} for s in ('G1','G2')]
 r=run(a,kit);assert r['ok'] and r['text'].startswith('지금 진열한 인기 상품') and r['description'].startswith('다시 오시면 5% 할인') and '비싼' not in r['text'],r
 b=dict(a,now=100299);assert run(b,kit)['forum']=='skipped: cooldown'
 r=run(dict(a,now=100300),kit);assert r['text'].startswith('오늘 기한 타임세일'),r
 assert not run(dict(a,card_path='card.json'),kit)['ok']
 return True
