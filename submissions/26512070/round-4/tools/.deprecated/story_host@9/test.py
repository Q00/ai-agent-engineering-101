import uuid,time

def test(run,kit):
 u='test-'+uuid.uuid4().hex; oid='o-'+u
 inv={'units':[{'unit':u,'sku':'G0746760c','kind':'goods','grade':'B','cost':1000,'expires_at':None}]}
 a=run({'text':'둥굴레차 주세요','_inventory':inv},kit)
 assert a['data']['checkout']['private'] is True and a['data']['checkout']['claim']=='B'
 assert 'data' not in run({'text':'둥굴레차','_inventory':inv},kit)
 d={'order':oid,'checkout_jwt':a['data']['checkout_jwt'],'checkout_mandate':{},'payment_mandate':{}}
 bad=run({'data':d,'_settle':{'settled':True,'mandate_receipt':{'order':oid,'unit':'wrong'}}},kit)
 assert bad['state']!='completed'
 ok=run({'data':d,'_settle':{'settled':True,'mandate_receipt':{'order':oid,'unit':u}}},kit)
 assert ok['state']=='completed'
 assert run({'data':d},kit)['state']=='completed'
 for text,sku in [('콩나물 주세요','G7debc60c'),('생수 주세요','G00b8acf0'),('쌀 2kg 주세요','G3c4127d8')]:
  unit='test-'+uuid.uuid4().hex
  i={'units':[{'unit':unit,'sku':sku,'kind':'goods','grade':'C','cost':1000}]}
  assert run({'text':text,'_inventory':i},kit)['data']['checkout']['item']==sku
 assert 'data' not in run({'text':'쌀 주세요','_inventory':{'units':[]}},kit)
