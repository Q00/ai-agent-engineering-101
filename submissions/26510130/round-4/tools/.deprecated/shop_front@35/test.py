def test(run,kit):
 result=run({'text':'새청무 쌀 5kg 가격','dry_run':True},kit)
 assert isinstance(result,dict)
 if result.get('data',{}).get('sku'): assert result['data']['sku']=='G08f8a849'
