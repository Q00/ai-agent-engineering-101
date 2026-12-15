def test(run,kit):
 assert 'error' in run({'items':[]},kit)
 r=run({'items':['둥굴레차'], 'dry_run':True},kit)
 assert len(r['data']['items'])==1 and r['data']['items'][0]['item']=='둥굴레차'
