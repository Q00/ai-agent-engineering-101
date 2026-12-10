def test(run,kit):
 g=run.__globals__;t=1796900000;D=86400
 u=dict(sku='G4e4eabdb',unit='u1',name='냉장고',grade='B',kind='goods',list_price=649000,cost=430000,supplied_at=t-2*D-3600,expires_at=None)
 v=dict(u,supplied_at=t-3*D-60)
 assert g['b_pct'](u,t)==(70,60) and g['b_pct'](v,t)==(60,50)
 for x in (dict(u,grade='A'),dict(u,grade='C'),dict(u,kind='food'),dict(u,expires_at=t+D),dict(u,supplied_at=t-3600)):assert g['b_pct'](x,t) is None
 g.update(_prev_bounds7=lambda u,p,t:(425766,519200),_prev_fp2=lambda u,p,t:519200)
 assert g['bstep_bounds'](u,{},t)==(389400,454300) and g['bstep_bounds'](v,{},t)==(324500,389400)
 assert g['bstep_bounds'](dict(u,grade='A'),{},t)==(425766,519200) and g['bstep_fp'](u,{},t)==454300 and g['bstep_fp'](dict(u,grade='A'),{},t)==519200
 g['_prev_bounds7']=lambda u,p,t:(100000,120000);assert g['bstep_bounds'](u,{},t)==(100000,120000)
 g['_prev_bounds7']=lambda u,p,t:None;assert g['bstep_bounds'](u,{},t) is None
 return run({},kit)['ok'] is False
