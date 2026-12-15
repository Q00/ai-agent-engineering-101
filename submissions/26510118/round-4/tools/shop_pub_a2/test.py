def test(run,kit):
 g=run.__globals__;p={'fixed':{},'adjustable':{}};F=1796619805
 u=dict(sku='G84e88e11',list_price=767250,cost=498405,supplied_at=F-200*3600,grade='C')
 assert g['first_price'](u,p,F+3600)==383625 and g['first_price'](u,p,F+86400)==230175
 assert g['first_price'](dict(u,supplied_at=F+86400),p,F+86400+100*3600)==383625
 assert g['card']()['name']==g['NAME'] and g['CAP']=={'G4e4eabdb':558140}
 return run({},kit)['ok'] is False
