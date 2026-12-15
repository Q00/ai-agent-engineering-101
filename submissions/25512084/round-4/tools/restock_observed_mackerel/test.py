def test(run,kit):
 r=run({},kit)
 assert r['ok'] is True
 assert r['sku']=='G82c2dc86'
 assert r['max_total']==9091
 assert r['minimum_remaining_seconds']==86400
 assert r['profit_at_limit']>=500
