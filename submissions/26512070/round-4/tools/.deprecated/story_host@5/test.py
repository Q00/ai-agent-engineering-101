import time,uuid
def test(run,kit):
    u='test-'+uuid.uuid4().hex;now=int(time.time());order={'order':'o-'+u,'acceptable':['sku'],'expires':now+500,'budget':5000}
    inv={'units':[{'unit':u,'sku':'sku','kind':'goods','grade':'B','cost':1000,'expires_at':None,'cert':{'unit':u}}]}
    a=run({'data':{'order':order},'_inventory':inv},kit)
    assert a['data']['checkout']['private'] is True and a['data']['checkout']['claim']=='B'
    b=run({'data':{'order':dict(order,order='other')},'_inventory':inv},kit)
    assert 'checkout_jwt' not in b.get('data',{})
    data={'order':order['order'],'checkout_jwt':a['data']['checkout_jwt'],'checkout_mandate':{},'payment_mandate':{}}
    c=run({'data':data,'_settle_status':503,'_settle':{}},kit)
    assert c['state']=='input_required'
    d=run({'data':data,'_settle':{'settled':True,'mandate_receipt':{'order':order['order'],'unit':u}}},kit)
    assert d['state']=='completed'
    e=run({'data':{'order':dict(order,order='third')},'_inventory':inv},kit)
    assert 'checkout_jwt' not in e.get('data',{})
