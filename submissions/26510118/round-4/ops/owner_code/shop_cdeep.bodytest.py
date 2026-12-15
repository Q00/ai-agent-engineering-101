def test(run,kit):
 g=run.__globals__;t=1796900000
 u=dict(sku='G84e88e11',unit='u1',name='삼성 건조기 DV90TA040TE 9kg',grade='C',kind='goods',list_price=767250,cost=400000,supplied_at=t-720000)
 assert g['deep_on'](u,t) and not g['deep_on'](dict(u,grade='B'),t) and not g['deep_on'](dict(u,supplied_at=t-468000),t)
 g.update(_prev_bounds6=lambda u,p,t:(1,2),_prev_fp=lambda u,p,t:5,BRAND='B')
 assert g['deep_bounds'](u,{},t)==(38363,76725) and g['deep_bounds'](dict(u,grade='A'),{},t)==(1,2) and g['deep_fp'](u,{},t)==76725
 C=[];g['_prev_make']=lambda d,s,*a:(C.append(s),dict(ok=True,unit='u1',sku=s or 'X',text='t'))[1]
 d=dict(units=[u,dict(u,sku='G9c9f8f94',unit='u2',grade='A')])
 x=g['deep_make'](d,'',{},[],{},[],t);assert C==['G84e88e11'] and x['text'].startswith('B | 정리 특가 삼성 건조기') and len(x['text'])<=160
 x=g['deep_make'](d,'',{},[],{},[dict(at=t-60,text=x['text'],sku='G84e88e11')],t);assert C[-1]=='' and x['text']=='t'
 return run({},kit)['ok'] is False
