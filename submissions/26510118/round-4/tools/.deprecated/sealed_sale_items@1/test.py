def test(run,kit):
 assert not run({'orders':['../']},kit)['ok']
 i='o-123456789abc';res=run({'orders':[i,i]},kit)
 assert res['items']==[{'order':i,'sku':'G12345678','name':'시험 품목'}],res
 return {'ok':True}