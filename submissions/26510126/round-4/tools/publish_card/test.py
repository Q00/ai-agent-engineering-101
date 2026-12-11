def test(run,kit):
 r=run({},kit)
 assert '실제 거래 확인은 아직' in r['card']['description']
 assert r['card']['skills'][0]['id']=='shop'
