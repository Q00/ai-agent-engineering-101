def test(run,kit):
 a=run({'skus':['X'],'qty':1,'live':False},kit)
 assert a['ok'] and a['mode']=='quote'
 b=run({'skus':['X'],'qty':1,'live':True,'expected_sale_price':100,'owner_authorization':'{}'},kit)
 assert not b['ok']
 c=run({'skus':['X'],'qty':0,'live':False},kit)
 assert not c['ok']