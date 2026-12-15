def test(run,kit):
 import os,json,time
 assert run({},kit)['error']=='SKU 필요'
 g=run.__globals__;original=g['_one'];calls=[]
 try:
  with open('stock_buy_tried.json','w',encoding='utf8') as f:json.dump({'old':{'ts':time.time(),'outcome':200},'bad':{'ts':time.time(),'outcome':'매입 조건 불충족'}},f)
  def fake(sku,args,kit):
   calls.append(sku)
   if sku=='wait':return {'sku':sku,'status':'sleep','sleep_seconds':42}
   return {'sku':sku,'status':200,'paid_total':2}
  g['_one']=fake
  r=run({'skus':['old','bad','new','wait','later'],'max_total':10,'fresh_budget':10},kit)
  assert calls==['new','wait'] and r['skipped']==['old','bad'] and r['skus']==['wait','later']
  with open('stock_buy_tried.json',encoding='utf8') as f:saved=json.load(f)
  assert saved['new']['outcome']==200 and 'wait' not in saved
  assert run({'skus':['new']},kit)['skipped']==['new']
 finally:
  g['_one']=original
  if os.path.exists('stock_buy_tried.json'):os.remove('stock_buy_tried.json')
