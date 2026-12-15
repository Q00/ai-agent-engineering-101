def test(run,kit):
 assert run({'expected_price':9700},kit)['ok']
 r=run({'expected_price':8100},kit)
 assert not r['ok'] and not r['checks']['info'] and not r['checks']['payload']
 return True