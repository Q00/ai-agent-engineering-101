import time
def test(run, kit):
 now=int(time.time())
 def fu(sku,name,grade,cost,lp,n,exp=None):
  return [{'sku':sku,'kind':'food','name':name,'grade':grade,'cost':cost,'list_price':lp,'expires_at':exp or now+86400*5,'supplied_at':now} for _ in range(n)]
 cur=[{'sku':'G000f6cda','kind':'goods','name':'암막커튼 540x230cm','grade':'A'},{'sku':'G000f6cda','kind':'goods','name':'암막커튼 540x230cm','grade':'B'}]
 sofa=[{'sku':'G00327e80','kind':'goods','name':'소파 다우닝 4인 천연가죽','grade':'A','cost':100000,'list_price':300000}]
 food=[]
 for i,s in enumerate(['Gab7c8b3d','G02f9f99c','G0011e806','G35745411','Gdd41552f','G1f5bc355']):
  food+=fu(s,'식품'+str(i),'A',1000,3000,1)
 base={'test_plan':{},'test_prices':{},'test_tuning':{},'test_turn':0}
 r=run(dict(base,test_units=cur,test_goods=True),kit)
 assert r.get('ok') and r['mode']=='goods', r
 assert '커튼 보증 없음' in r['text'] and '고장율' in r['text'] and '소파' not in r['text'], r['text']
 r=run(dict(base,test_units=cur+food),kit)
 assert r.get('ok') and r['mode']=='food' and len(r['text'])<=240, r
 assert '보증' not in r['text'] and '커튼' not in r['text'] and '소파' not in r['text'], r['text']
 r=run(dict(base,test_units=food),kit)
 assert r.get('ok') and '보증' not in r['text'], r
 r=run(dict(base,test_units=sofa+cur,test_goods=True),kit)
 assert r.get('ok') and '72시간' in r['text'], r
 r=run(dict(base,test_units=sofa+cur+food),kit)
 assert r.get('ok') and r['mode']=='food' and '72시간' not in r['text'] and '소파' not in r['text'], r
 r=run(dict(base,test_units=cur,test_goods=True,test_last='',test_last_mode='goods'),kit)
 assert r.get('ok') and r['mode']=='goods', r
 r=run(dict(base,test_units=cur+food,test_goods=True,test_last='',test_last_mode='goods'),kit)
 assert r.get('ok') and r['mode']=='food', r
 r=run(dict(base,test_units=fu('G35745411','시금치','C',1000,3000,1,now+3600)),kit)
 assert r.get('ok') and r['prices']==[[1223,1021]], r
 r=run(dict(base,test_units=cur,test_goods=True),kit)
 assert '9,900' in r['text'] and '35,000' not in r['text'], r['text']
 r=run(dict(base,test_units=cur+food),kit)
 assert '9,900' not in r['text'] and '35,000' not in r['text'] and len(r['text'])<=240, r['text']
 r=run(dict(base,test_units=fu('G35745411','시금치','A',1000,30000,1),test_prices={'G35745411':2000}),kit)
 assert r.get('ok') and r['prices']==[[2000,1273]], r
 r=run(dict(base,test_units=fu('G35745411','시금치','C',1000,30000,1),test_prices={'G35745411':2000},test_grade={'G35745411':{'C':1500}}),kit)
 assert r.get('ok') and r['prices']==[[1500,1273]], r
 hotc=fu('G08f8a849','쌀','B',5000,15000,1)+fu('Gab7c8b3d','계란','A',3000,9000,1)+fu('G42d033fd','부추','C',2000,6000,1,now+3600)+fu('G3c4127d8','백미','C',2000,6000,1)
 r=run(dict(base,test_units=hotc,test_plan={'G08f8a849':86,'Gab7c8b3d':56,'G3c4127d8':17}),kit)
 assert r.get('ok') and r['skus']==['G08f8a849','Gab7c8b3d','G42d033fd','G3c4127d8'] and '임박' in r['text'] and r['text'].startswith('[kcwarni-mart] 쌀'), r
 return True
