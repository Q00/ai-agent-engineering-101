def test(run,kit):
 g=run.__globals__; now=1000000
 u={'unit':'a','sku':'G02f9f99c','grade':'C','expires_at':now+36000,'supplied_at':now-25*3600}
 e=[{'kind':'settle','ts':now-1,'data':{'sku':u['sku'],'grade':'C','amount':6000}}]
 assert g['clearance_price'](u,e,now,{})==2399
 fresh={'unit':'b','sku':'G08f8a849','grade':'B','expires_at':now+400*3600,'supplied_at':now-3*86400}
 assert g['clearance_price'](fresh,e,now,{}) is None
 result=run({'text':'총각김치 떨이','dry_run':True},kit)
 assert isinstance(result,dict)
