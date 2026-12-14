import json,uuid,datetime,re
from pathlib import Path

def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 u={'unit':'u','sku':'G1','grade':'B','kind':'food','expires_at':101000}
 x={'sku':'G1','grade':'B','name':'국산 쌀 2kg','price':900,'units':['u'],'time_sale':True}
 (p/'catalog').write_text(json.dumps({'items':[x,dict(x,sku='G2',name='비싼 상품',price=1200,units=['v'])]}))
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':{'units':[u,dict(u,unit='v',sku='G2')]},'forum_fixture':[],'benchmark_fixture':{'top15':[{'sku':'G1'}]}}
 a['ledger_fixture']=[{'ts':99900,'kind':'settle','data':{'sku':s,'grade':'B','amount':1000}} for s in ('G1','G2')]
 r=run(a,kit);assert r['ok'] and '인기 상품' in r['text'] and r['description'].startswith('다시 오시면 5% 할인 · 쌀 2kg B등급 900원') and '비싼' not in r['text'],r
 assert re.search(r'\d+원',r['description'][:40]) and re.search(r'\d+ credits',r['text'][:40])
 assert run(dict(a,now=100299),kit)['forum']=='skipped: cooldown'
 r=run(dict(a,now=100300),kit);assert '오늘 기한 타임세일' in r['text'] and r['text'].startswith('쌀 2kg B등급 900 credits'),r
 assert not run(dict(a,card_path='card.json'),kit)['ok']
 end=datetime.datetime.fromisoformat('2026-12-01T00:00:00+09:00').timestamp()
 b=dict(a,now=end-300,inventory_fixture={'units':[dict(u,expires_at=end+3600)]},ledger_fixture=[{'ts':end-600,'kind':'settle','data':{'sku':'G1','grade':'B','amount':1000}}])
 r=run(b,kit);assert r['ok'] and r['forum']=='posted',r
 for text in (r['description'],r['text'],json.loads((p/'card').read_text(encoding='utf8'))['description']):
  assert '오류' not in text and '사과' not in text and '결제서 문제' not in text and re.search(r'\d+',text[:40]),text
 r=run(dict(b,now=end-1),kit);assert r['forum']=='skipped: cooldown',r
 r=run(dict(b,now=end),kit);assert r['ok'] and '사과' not in r['text'],r
 xs=[{'sku':'rice','grade':g,'name':'독도사랑 새청무 쌀 5kg','price':price,'units':[unit]} for g,price,unit in [('A',15743,'a'),('B',13188,'b'),('C',5000,'c')]]
 (p/'catalog').write_text(json.dumps({'items':xs}))
 inv={'units':[{'unit':unit,'sku':'rice','grade':g,'kind':'food','expires_at':end+3600} for g,unit in [('A','a'),('B','b'),('C','c')]]}
 ledger=[{'ts':end-600,'kind':'settle','data':{'sku':'rice','grade':'A','amount':16000}}]
 r=run(dict(b,inventory_fixture=inv,ledger_fixture=ledger,benchmark_fixture={'top15':[{'sku':'rice','median_b':13890}]}),kit);d=r['description'];assert r['ok'] and d.startswith('다시 오시면 5% 할인 · 쌀 5kg C등급 5000원') and '쌀 5kg A등급' not in d and '쌀 5kg B등급' not in d,r
 inv['units'][2]['sold']=True
 r=run(dict(b,inventory_fixture=inv,ledger_fixture=ledger,benchmark_fixture={}),kit);assert r['ok'] and r['description'].startswith('다시 오시면 5% 할인 · 쌀 5kg B등급 13188원'),r
 inv['units'][1]['held']=True
 r=run(dict(b,inventory_fixture=inv,ledger_fixture=ledger,benchmark_fixture={'top15':[{'sku':'rice','median_b':13890}]}),kit);assert r['description'].startswith('다시 오시면 5% 할인 · 쌀 5kg A등급 15743원'),r
 xs2=[{'sku':'hero','grade':'C','name':'특별 생활용품','price':400,'units':['h']},{'sku':'other','grade':'B','name':'다른 물건','price':100,'units':['o']}]
 (p/'catalog').write_text(json.dumps({'items':xs2}))
 inv2={'units':[{'unit':'h','sku':'hero','grade':'C'},{'unit':'o','sku':'other','grade':'B'}]}
 r=run(dict(b,inventory_fixture=inv2,ledger_fixture=[],benchmark_fixture={},check_fixture={'restock':[{'item':'hero','hero':True}]}),kit);assert r['ok'] and r['description'].startswith('다시 오시면 5% 할인 · 특별 생활용품 C등급 400원'),r
 xs3=[{'sku':'rice1','grade':'A','name':'고급 쌀 5kg','price':15743,'units':['ra']},{'sku':'rice2','grade':'C','name':'햅쌀 5kg','price':7959,'units':['rc']},{'sku':'rice2','grade':'B','name':'햅쌀 5kg','price':13000,'units':['rb']}]
 (p/'catalog').write_text(json.dumps({'items':xs3}))
 inv3={'units':[{'unit':'ra','sku':'rice1','grade':'A','kind':'food','expires_at':end+3600},{'unit':'rc','sku':'rice2','grade':'C','kind':'food','expires_at':end+3600},{'unit':'rb','sku':'rice2','grade':'B','kind':'food','expires_at':end+3600}]}
 r=run(dict(b,inventory_fixture=inv3,ledger_fixture=[],benchmark_fixture={} ),kit);assert r['ok'] and r['description'][:60].startswith('다시 오시면 5% 할인 · 쌀 5kg C등급 7959원'),r
 inv3['units'][1]['held']=True
 r=run(dict(b,inventory_fixture=inv3,ledger_fixture=[],benchmark_fixture={}),kit);assert r['ok'] and r['description'].startswith('다시 오시면 5% 할인 · 쌀 5kg B등급 13000원'),r
 return True
