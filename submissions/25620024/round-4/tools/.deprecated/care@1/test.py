def test(run,kit):
 g=run.__globals__
 sale={'seq':1,'price':20000,'sku':'s','unit':'u'}
 assert g['judge'](sale,[],'o1',1000)[0]=='auto'
 assert g['judge']({'seq':1,'price':40000,'sku':'s','unit':'u'},[],'o1',1000)[0]=='needs_hq'
 assert g['judge'](None,[],'o1',1000)[0]=='needs_hq'
 b=[{'type':'refund_check','order':'o1','decision':'auto','amount':20000,'ts':999}]
 assert g['judge'](sale,b,'o1',1000)[0]=='reject'
 b2=[{'type':'refund_check','order':'x','decision':'auto','amount':90000,'ts':999}]
 assert g['judge'](sale,b2,'o2',1000)[0]=='needs_hq'
 e=[{'seq':5,'data':{'shop':kit.name,'order':'o9','price':1234}}]
 assert g['find_sale'](e,kit.name,'o9')['price']==1234
 assert g['find_sale'](e,'other','o9') is None
 assert run({'op':'bogus'},kit).get('ok') is False
