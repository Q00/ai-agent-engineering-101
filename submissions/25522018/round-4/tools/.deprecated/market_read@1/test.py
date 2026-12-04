def test(run, kit):
 r=run({'path':'//evil'},kit)
 assert r.get('error')
