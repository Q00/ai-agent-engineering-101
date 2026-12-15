def test(run,kit):
 r=run({},kit)
 assert r['status']=='blocked' and r['payment_enabled'] is False
 assert set(r['files'])=={'market-expansion-migration.json','market_expansion_v2_state.json','market-expansion-policy.json'}
