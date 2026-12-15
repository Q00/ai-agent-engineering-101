def test(run,kit):
 r=run({'dry_run':True},kit); assert isinstance(r,dict) and 'grain_debug' in r and r['appliance_start']==1796218800
