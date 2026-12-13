def test(run,kit):
 assert not run({'orders':['../']},kit)['ok']
 i='o-123456789abc';j='o-123456789ab0';res=run({'orders':[i,i,j]},kit)
 assert res['items']==[{'order':i,'sku':'G12345678','name':'시험 품목'},{'order':j,'error':'unverified'}],res
 return {'ok':True}