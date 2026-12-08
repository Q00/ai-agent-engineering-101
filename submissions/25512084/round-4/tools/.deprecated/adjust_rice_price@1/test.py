def test(run,kit):
 r=run({},kit)
 assert r['ok'] and r['price']==13500
