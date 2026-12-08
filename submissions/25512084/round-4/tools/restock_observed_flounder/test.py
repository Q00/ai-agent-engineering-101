def test(run,kit):
 r=run({},kit)
 assert r['ok'] is True
 assert r['sku']=='G045659e8'
 assert r['max_total']==10675
 assert r['minimum_remaining_seconds']==86400
 assert r['profit_at_limit']>=500
