def test(run,kit):
    for scenario in ('rice','egg20','unit_clearance'):
        r=run({'scenario':scenario},kit)
        assert r['ok'],r
        assert r['quoted_unit']==r['signed_unit'] and r['fake_sign_calls']==1,r
        assert all(r['payload_fields'].values()),r
