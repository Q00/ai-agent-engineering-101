def test(run,kit):
 with open('shop_front_v31_snapshot.py',encoding='utf-8') as f:s=f.read()
 patched=run.__globals__['patch'](s.replace("'kingsssik'",'kingsssik'))
 assert "'data':offer" in patched
 compile(patched,'test','exec')
 result=run({'text':'새청무 쌀 5kg 가격','dry_run':True},kit)
 assert isinstance(result,dict)
 if result.get('data',{}).get('sku'): assert result['data']['sku']=='G08f8a849'
