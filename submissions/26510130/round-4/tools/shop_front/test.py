def test(run,kit):
 g=run.__globals__;now=1000000;u={'unit':'a','sku':'G02f9f99c','grade':'C','expires_at':now+36000,'supplied_at':now-25*3600};e=[{'kind':'settle','ts':now-1,'data':{'sku':u['sku'],'grade':'C','amount':6000}}]
 assert g['clearance_price'](u,e,now,{})==1943
 with open('shop_front_v31_snapshot.py',encoding='utf-8') as f:s=f.read()
 p=g['patch'](s.replace("'kingsssik'",'kingsssik'));compile(p,'test','exec');assert "ns={'clearance_price':clearance_price}" in p
 result=run({'text':'총각김치 떨이','dry_run':True},kit);assert isinstance(result,dict)
