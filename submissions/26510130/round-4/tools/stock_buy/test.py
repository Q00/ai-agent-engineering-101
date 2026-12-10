def test(run,kit):
 import time,json
 assert run({},kit)['error']=='SKU 필요'
 g=run.__globals__;check=g['_checks']
 deals=[{'data':{'grade':'A','amount':18200}} for _ in range(3)]+[{'data':{'grade':'B','amount':14700}} for _ in range(5)]
 units=[{'grade':'A','cost':13482},{'grade':'B','cost':11490}]
 cs,ok=check(units,deals,False,time.time())
 assert cs[0]['T']==18199 and cs[1]['T']==14699 and all(ok)
 cs,ok=check([{'grade':'A','cost':20000},units[1]],deals,False,time.time())
 assert ok==[False,True]
 cs,ok=check([units[0]],deals[0:2]+deals[3:],False,time.time())
 assert cs[0]['T']==14699
 original=g['_one'];calls=[]
 try:
  with open('stock_buy_tried.json','w',encoding='utf8') as f:json.dump({'old':{'ts':time.time(),'outcome':200}},f)
  def fake(sku,args,kit):
   calls.append(sku);return {'sku':sku,'status':'sleep','sleep_seconds':50} if sku=='wait' else {'sku':sku,'error':'매입 조건 불충족'}
  g['_one']=fake
  r=run({'skus':['old','new','wait','later']},kit)
  assert r['skipped']==['old'] and calls==['new','wait'] and r['skus']==['wait','later']
  with open('stock_buy_tried.json',encoding='utf8') as f: tried=json.load(f)
  assert tried['new']['outcome']=='매입 조건 불충족' and 'wait' not in tried
 finally:g['_one']=original
