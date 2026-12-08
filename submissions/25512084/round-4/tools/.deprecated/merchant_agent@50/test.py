def test(run,kit):
 assert kit.testing
 r=run({'text':'생수','task_id':'t1'},kit)
 assert r.get('state') in ('completed','input_required')
 if r.get('state')=='completed': assert 'checkout_jwt' in r.get('data',{}) and 'checkout' not in r.get('data',{})
