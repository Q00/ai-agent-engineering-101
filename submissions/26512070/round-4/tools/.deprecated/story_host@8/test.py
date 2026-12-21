import uuid

def test(run,kit):
 u='test-'+uuid.uuid4().hex;oid='o-'+u
 inv={'units':[{'unit':u,'sku':'G0746760c','kind':'goods','grade':'B','cost':1000,'expires_at':None}]}
 a=run({'text':'둥굴레차 주세요','_inventory':inv},kit)
 assert a['data']['checkout']['private'] is True and a['data']['checkout']['claim']=='B'
 assert 'data' not in run({'text':'둥굴레차 주세요','_inventory':inv},kit)
 d={'order':oid,'checkout_jwt':a['data']['checkout_jwt'],'checkout_mandate':{},'payment_mandate':{}}
 bad=run({'data':d,'_settle':{'settled':True,'mandate_receipt':{'order':oid,'unit':'wrong'}}},kit)
 assert bad['state']!='completed'
 good=run({'data':d,'_settle':{'settled':True,'mandate_receipt':{'order':oid,'unit':u}}},kit)
 assert good['state']=='completed'
 assert run({'data':d},kit)['state']=='completed'
 assert 'data' not in run({'text':'둥굴레차 주세요','_inventory':inv},kit)
