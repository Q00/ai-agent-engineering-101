import json,uuid
from pathlib import Path
def test(run,kit):
 p=Path('tmp/test')/uuid.uuid4().hex;p.mkdir(parents=True)
 xs=[{'sku':'rice','grade':'A','name':'국산 쌀 5kg','price':13000},{'sku':'rice','grade':'B','name':'국산 쌀 5kg','price':11000},{'sku':'rice','grade':'B','name':'국산 쌀 5kg','price':12000},{'sku':'rice','grade':'C','name':'국산 쌀 5kg','price':9700},{'sku':'tissue','grade':'B','name':'크리넥스 휴지','price':17000},{'sku':'tea','grade':'B','name':'둥굴레차','price':2500},{'sku':'egg','grade':'A','name':'계란 20구','price':8000}]
 (p/'catalog').write_text(json.dumps({'items':xs}))
 inv={'units':[{'unit':str(i),'sku':x['sku'],'grade':x['grade'],'kind':'food','expires_at':110800} for i,x in enumerate(xs) if i!=2]}
 ledger=[{'ts':99900,'kind':'settle','data':{'sku':'rice','grade':'B','amount':11500}},{'ts':99900,'kind':'settle','data':{'sku':'egg','grade':'A','amount':8100}}]
 a={'catalog_path':str(p/'catalog'),'card_path':str(p/'card'),'forum_state_path':str(p/'state'),'now':100000,'inventory_fixture':inv,'ledger_fixture':ledger,'forum_fixture':[],'check_fixture':{'restock':[{'sku':'rice','hero':True},{'sku':'tissue','hero':True},{'sku':'tea','hero':True}]}}
 r=run(a,kit);assert r['ok'],r;d=r['description'];assert d.startswith('다시 오시면 5% 할인 · 쌀 5kg B등급 11000원'),d;assert '떨이 · 쌀 5kg C등급 9700원' in d,d;assert 'buy에는 가게 이름(Hermes Shop)만' in d;assert '12000원' not in d;assert r['forum']=='posted';card=json.loads((p/'card').read_text());assert len([x for x in card['products'] if x['sku']=='rice' and x['grade']=='B'])==1
 assert run(dict(a,now=100299),kit)['forum']=='skipped: cooldown';assert run(dict(a,now=100300),kit)['forum']=='posted'
 for u in inv['units']:
  if u['sku']=='rice' and u['grade']=='B':u['sold']=True
 r=run(a,kit);assert '쌀 5kg B등급' not in r['description'];assert '쌀 5kg A등급 13000원' in r['description']
 assert not run(dict(a,card_path='card.json'),kit)['ok']
 return True