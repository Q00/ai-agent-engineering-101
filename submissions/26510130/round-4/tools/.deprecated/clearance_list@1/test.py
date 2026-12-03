def test(run,kit):
 import inspect
 ns=run.__globals__; calc=ns['calculate']; now=1000000
 units=[{'unit':'a','sku':'G02f9f99c','grade':'C','name':'김치','cost':8000,'expires_at':now+36000,'supplied_at':now-25*3600},{'unit':'b','sku':'x','grade':'A','name':'x','supplied_at':now-3600,'expires_at':now+100000}]
 entries=[{'kind':'settle','ts':now-1,'data':{'sku':'G02f9f99c','grade':'C','amount':6000}}]
 out=calc(units,entries,now);assert len(out)==1 and out[0]['price']==2399 and out[0]['median']==6000
 assert calc(units,entries,now,'x')==[]
