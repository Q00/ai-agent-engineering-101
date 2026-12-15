def test(run,kit):
 import time
 n=int(time.time())
 food=[{'kind':'food','sku':'S%d'%i,'name':'[브랜드] 식품%d 이름이길다'%i,'cost':1000+i,'list_price':9000,'grade':'B','expires_at':n+86400*(2+i),'supplied_at':n} for i in range(7)]
 r=run({'test_units':food},kit)
 assert r['ok'] and r['text'].count('크레딧(')==5 and len(r['text'])<=400, r
 g=[{'kind':'goods','sku':'G00327e80','name':'[다우닝] 플라나 베이직 소파','grade':'A','cost':1358364,'list_price':2246800,'expires_at':None,'supplied_at':n}]
 r2=run({'test_units':food+g,'test_goods':True},kit)
 assert r2['ok'] and '190,000' in r2['text'] and '크레딧(' not in r2['text'], r2
