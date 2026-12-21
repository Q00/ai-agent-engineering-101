import uuid,time

def test(run,kit):
 u='test-'+uuid.uuid4().hex;oid='o-'+u
 inv={'units':[{'unit':u,'sku':'G0746760c','kind':'goods','grade':'B','cost':10000}]}
 a={'data':{'order':{'order':oid,'acceptable':['G0746760c'],'expires':time.time()+300}},'_inventory':inv}
 r=run(a,kit); c=r['data']['checkout'];assert c['price']==10633 and c['private'] is True and c['unit']==u
 assert 'data' not in run(a,kit)
 d={'order':oid,'checkout_jwt':r['data']['checkout_jwt'],'checkout_mandate':{},'payment_mandate':{}}
 bad=run({'data':d,'_settle':{'settled':True,'mandate_receipt':{'unit':'wrong','order':oid}}},kit);assert bad['state']!='completed'
 good=run({'data':d,'_settle':{'settled':True,'mandate_receipt':{'unit':u,'order':oid}}},kit);assert good['state']=='completed'
 assert run({'data':d},kit)['state']=='completed'
