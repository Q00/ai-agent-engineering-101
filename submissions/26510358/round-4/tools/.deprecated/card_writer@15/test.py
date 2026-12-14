import json,uuid,datetime
from pathlib import Path

def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 u={'unit':'u','sku':'G1','grade':'B','kind':'food','expires_at':101000}
 x={'sku':'G1','grade':'B','name':'국산 쌀 2kg','price':900,'units':['u'],'time_sale':True}
 (p/'catalog').write_text(json.dumps({'items':[x,dict(x,sku='G2',name='비싼 상품',price=1200,units=['v'])]}))
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':{'units':[u,dict(u,unit='v',sku='G2')]},'forum_fixture':[],'benchmark_fixture':{'top15':[{'sku':'G1'}]}}
 a['ledger_fixture']=[{'ts':99900,'kind':'settle','data':{'sku':s,'grade':'B','amount':1000}} for s in ('G1','G2')]
 r=run(a,kit);assert r['ok'] and r['text'].startswith('지금 진열한 인기 상품') and r['description'].startswith('다시 오시면 5% 할인') and '비싼' not in r['text'],r
 assert run(dict(a,now=100299),kit)['forum']=='skipped: cooldown'
 r=run(dict(a,now=100300),kit);assert r['text'].startswith('오늘 기한 타임세일'),r
 assert not run(dict(a,card_path='card.json'),kit)['ok']
 end=datetime.datetime.fromisoformat('2026-12-01T00:00:00+09:00').timestamp()
 event='재방문 이벤트: 어젯밤 계란·두부 결제서 오류 사과, 지금 정상 판매 · 다시 문의하시면 5% 할인'
 b=dict(a,now=end-300,inventory_fixture={'units':[dict(u,expires_at=end+3600)]},ledger_fixture=[{'ts':end-600,'kind':'settle','data':{'sku':'G1','grade':'B','amount':1000}}])
 r=run(b,kit);assert r['ok'] and r['description'].startswith('다시 오시면 5% 할인') and event in r['description'] and r['text'].splitlines()[0]==event,r
 assert event in json.loads((p/'card').read_text(encoding='utf8'))['description']
 r=run(dict(b,now=end-1),kit);assert r['forum']=='skipped: cooldown' and event in r['description'],r
 r=run(dict(b,now=end),kit);assert r['ok'] and r['description'].startswith('다시 오시면 5% 할인') and event not in r['text'],r
 xs=[{'sku':'rice','grade':g,'name':'독도사랑 새청무 쌀 5kg','price':price,'units':[unit]} for g,price,unit in [('A',15743,'a'),('B',13188,'b'),('C',5000,'c')]]
 (p/'catalog').write_text(json.dumps({'items':xs}))
 inv={'units':[{'unit':unit,'sku':'rice','grade':g,'kind':'food','expires_at':end+3600,**({'sold':True} if g=='C' else {})} for g,unit in [('A','a'),('B','b'),('C','c')]]}
 ledger=[{'ts':end-600,'kind':'settle','data':{'sku':'rice','grade':'A','amount':16000}}]
 r=run(dict(b,inventory_fixture=inv,ledger_fixture=ledger,benchmark_fixture={'top15':[{'sku':'rice','median_b':13890}]}),kit);d=r['description'];assert r['ok'] and '쌀 5kg B 13188원' in d[:60] and d.index('쌀 5kg B')<d.index('쌀 5kg A') and 'C 5000원' not in d and event in d,r
 r=run(dict(b,inventory_fixture=inv,ledger_fixture=ledger,benchmark_fixture={}),kit);assert r['ok'] and '쌀 5kg B 13188원' in r['description'][:60],r
 inv['units'][1]['held']=True
 r=run(dict(b,inventory_fixture=inv,ledger_fixture=ledger,benchmark_fixture={'top15':[{'sku':'rice','median_b':13890}]}),kit);assert '쌀 5kg B 13188원' not in r['description'],r
 return True
