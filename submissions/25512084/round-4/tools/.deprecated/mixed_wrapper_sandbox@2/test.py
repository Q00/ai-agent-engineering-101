def test(run,kit):
 r=run({},kit)
 assert r['synthetic_inventory']==2 and r['snapshot_count']==2 and len(r['replies'])==3
 assert not any(r['data_present']) and not r['sign_attempts'] and not r['hold_created']
