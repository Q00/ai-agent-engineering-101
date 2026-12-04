def test(run,kit):
 r=run({},kit)
 assert not r['ok'] and r.get('payment_enabled',False)==False
