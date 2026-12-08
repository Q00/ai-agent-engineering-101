def test(run,kit):
 r=run({'items':['agents'],'buyer_cards':True},kit)
 assert 'agents' in r and isinstance(r['agents']['found'],list)
 assert all('buyer' in x.get('roles',[]) and x.get('card') for x in r['agents']['found'])
