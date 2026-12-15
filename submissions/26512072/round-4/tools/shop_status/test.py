def test(run,kit):
 x=run({},kit)
 assert x['status'] in (200,401)
 if x['status']==200: assert 'inventory' in x['body']
