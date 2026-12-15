def test(run,kit):
 assert kit.testing
 r=run({},kit)
 assert r.get('purchased') is False
 assert r.get('max_total') == 4735
