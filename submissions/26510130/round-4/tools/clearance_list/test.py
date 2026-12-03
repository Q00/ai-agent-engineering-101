def test(run,kit):
 calc=run.__globals__['calculate']; now=1000000; starts={}
 units=[{'unit':'a','sku':'G02f9f99c','grade':'C','name':'김치','cost':8000,'expires_at':now+36*3600,'supplied_at':now-25*3600},{'unit':'b','sku':'x','grade':'C','supplied_at':now-100*3600,'expires_at':now+100*3600}]
 entries=[{'kind':'settle','ts':now-1,'data':{'sku':'G02f9f99c','grade':'C','amount':6000}}]
 out=calc(units,entries,now,starts=starts); assert out[0]['price']==5999 and out[0]['six_hour_cuts']==0
 assert starts['a']==now and starts['b']==now
 assert calc(units,entries,now,'absent',starts)==[]