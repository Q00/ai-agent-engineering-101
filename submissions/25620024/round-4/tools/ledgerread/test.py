def test(run,kit):
 g=run.__globals__
 e=[{'seq':1,'ts':1,'kind':'settle','data':{'shop':'a','price':5}},{'seq':2,'ts':2,'kind':'settle','data':{'shop':'b'}}]
 r=g['pick'](e,'a')
 assert len(r)==1 and r[0]['seq']==1
 assert g['pick'](None,'a')==[]
