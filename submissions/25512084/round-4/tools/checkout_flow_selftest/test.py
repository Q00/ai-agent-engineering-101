def test(run,kit):
    for scenario in ('rice','egg20','unit_clearance'):
        r=run({'scenario':scenario},kit)
        assert r['ok'],r
        assert r['quoted_unit']==r['signed_unit'] and r['fake_sign_calls']==1,r
        assert all(r['payload_fields'].values()),r
        if scenario=='unit_clearance':
            assert all(r['checks'][k] for k in ('at_window','expired','outside_window','other_unit','changed_expiry')),r
