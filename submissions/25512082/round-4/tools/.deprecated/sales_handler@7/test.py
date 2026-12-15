def test(run,kit):
 import time,copy
 now=int(time.time());m={'inventory':[{'sku':'G100','unit':'u1','grade':'A','cert':'c','cost':1000,'expires_at':now+8000}],'offers':{},'issued':[],'card':{'products':[{'sku':'G100','unit':'u1','grade':'A','price':2000}]}}
 def call(text='',data=None,mock=None,task='t1'):
  return run({'text':text,'data':data or {},'task_id':task,'_mock':mock or m},kit)
 d={'acceptable':True,'sku':'G100','grade':'A','quantity':1,'budget':2000}
 a=call(data=d);assert a.get('data',{}).get('checkout_jwt')
 assert call('G100 A등급 1개 구매할게요 2,000원')['data']['checkout_jwt']
 assert call('1개 A등급 G100 구매하겠습니다')['data']['checkout_jwt']
 assert call(data={**d,'budget':1999})=={'defer':True}
 assert call(data={**d,'grade':'B'})=={'defer':True}
 assert call(data={**d,'quantity':2})=={'defer':True}
 x=copy.deepcopy(m);x['offers']={'u1':now};x['issued']=[{'task_id':'t1','sku':'G100','grade':'A','unit':'u1','price':2000,'jwt':'original'}]
 assert call(data=d,mock=x)['data']['checkout_jwt']=='original'
 x['issued'][0].pop('sku');assert call(data=d,mock=x)=={'defer':True}
 x=copy.deepcopy(m);x['inventory'][0]['expires_at']=now+3900;assert call(data=d,mock=x)=={'defer':True}
 x=copy.deepcopy(m);x['inventory'][0]['expires_at']=None;assert call(data=d,mock=x)['data']['checkout_jwt']
 assert call('G100 A등급 1개 가격 문의')=={'defer':True}
