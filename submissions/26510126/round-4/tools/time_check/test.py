def test(run,kit):
 r=run({'epochs':[0]},kit); assert r['values'][0]['kst'].startswith('1970-01-01T09:00:00')
