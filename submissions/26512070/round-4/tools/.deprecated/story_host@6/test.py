import time,uuid

def test(run,kit):
 u='test-'+uuid.uuid4().hex;oid='o-'+u
 inv={'units':[{'unit':u,'sku':'sku','kind':'goods','grade':'B','cost':1000,'expires_at':None,'cert':{'unit':u}}]}
 a=run({'data':{'sku':'sku'},'_inventory':inv},kit)
 assert a['data']['checkout']['private'] is True
 assert a['data']['checkout']['claim']=='B'
 b=run({'data':{'sku':'sku'},'_inventory':inv},kit)
 assert 'data' not in b
 d={'order':oid,'checkout_jwt':a['data']['checkout_jwt'],'checkout_mandate':{},'payment_mandate':{}}
 bad=run({'data':d,'_settle_status':503,'_settle':{}},kit)
 assert bad['state']=='input_required'
 wrong=run({'data':d,'_settle':{'settled':True,'mandate_receipt':{'unit':'wrong','order':oid}}},kit)
 assert wrong['state']=='input_required'
 good=run({'data':d,'_settle':{'settled':True,'mandate_receipt':{'unit':u,'order':oid}}},kit)
 assert good['state']=='completed'
 assert run({'data':{'sku':'sku'},'_inventory':inv},kit).get('data') is None
