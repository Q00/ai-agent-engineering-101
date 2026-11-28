def test(run,kit):
 r=run({},kit);assert 'matches' in r and 'unmet_requests' in r and r['new_logged']==0
