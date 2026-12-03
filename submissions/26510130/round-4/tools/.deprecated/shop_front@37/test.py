def test(run,kit):
 g=run.__globals__;calc=g['clearance_price'];now=1000000
 u={'unit':'a','sku':'G02f9f99c','grade':'C','expires_at':now+36000,'supplied_at':now-25*3600}
 e=[{'kind':'settle','ts':now-1,'data':{'sku':u['sku'],'grade':'C','amount':6000}}]
 assert calc(u,e,now,{})==1943
 assert calc(dict(u,grade='A',expires_at=now+100000,supplied_at=now),e,now,{}) is None
 with open('shop_front_v31_snapshot.py',encoding='utf-8') as f:s=f.read()
 p=g['patch'](s.replace("'kingsssik'",'kingsssik'));compile(p,'test','exec');assert 'clearance_value=clearance_price' in p and "'data':offer" in p
 result=run({'text':'새청무 쌀 5kg 가격','dry_run':True},kit);assert isinstance(result,dict)
