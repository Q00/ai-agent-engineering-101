def test(run,kit):
 r=run({'tool':'customer_handler','hours':48},kit)
 assert isinstance(r,dict) and r.get('tool')=='customer_handler'
 assert 'versions' in r and 'warn' in r
