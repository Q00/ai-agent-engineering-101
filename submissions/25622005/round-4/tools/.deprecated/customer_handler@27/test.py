def test(run,kit):
 a=run({'text':'계란 주세요'},kit); assert a['data']['price']==1700 and a['data']['cert']=='cert1'
 b=run({'text':'생수를 한 팩 살게요'},kit); assert b['data']['price']==1900 and b['data']['cert']=='cert2'
 c=run({'text':'사과 얼마예요?'},kit); assert '2000' in c['reply'] and 'data' not in c
 d=run({'text':'Gab7c8b3d 구매할게요'},kit); assert d['data']['sku']=='Gab7c8b3d'
 e=run({'text':'Gab7c8b3d 가격?'},kit); assert '1700' in e['reply'] and 'data' not in e
 assert run({'text':'생수 할인해 주세요'},kit).get('defer') is True