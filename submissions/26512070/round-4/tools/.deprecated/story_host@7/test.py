import uuid

def test(run,kit):
 u='test-'+uuid.uuid4().hex;oid='o-'+u
 inv={'units':[{'unit':u,'sku':'G159be1f8','kind':'goods','grade':'B','cost':1000,'expires_at':None,'cert':{'unit':u}}]}
 a=run({'text':'취나물 주세요','_inventory':inv},kit)
 assert a['data']['checkout']['private'] is True and a['data']['checkout']['claim']=='B'
 assert 'data' not in run({'text':'취나물 주세요','_inventory':inv},kit)
 d={'order':oid,'checkout_jwt':a['data']['checkout_jwt'],'checkout_mandate':{},'payment_mandate':{}}
 bad=run({'data':d,'_settle':{'settled':False}},kit)
 assert bad['state']=='input_required'
 good=run({'data':d,'_settle':{'settled':True,'mandate_receipt':{'unit':u,'order':oid}}},kit)
 assert good['state']=='completed'
 assert run({'data':d},kit)['state']=='completed'
 greeting=run({'text':'안녕하세요'},kit)
 assert '15,840' not in greeting['reply']
