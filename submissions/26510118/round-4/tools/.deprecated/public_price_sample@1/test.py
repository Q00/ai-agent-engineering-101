def test(run,kit):
 s='G12345678';a=run({'skus':[s],'round':4},kit)
 assert a['items'][s]['other_stock']==2 and a['items'][s]['public_sale_count']==1 and a['sealed_skipped']==1,a
 assert a['items'][s]['latest_public_sales']==[{'seq':10,'ts':None,'amount':123}]
 assert 'private' not in str(a) and 'example.test' not in str(a)
 assert run({'skus':[s],'round':5},kit)['items'][s]['public_sale_count']==0
 assert not run({'skus':['../']},kit)['ok']
 return {'ok':True}