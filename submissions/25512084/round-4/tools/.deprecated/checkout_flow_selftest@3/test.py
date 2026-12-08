def test(run,kit):
    for scenario in ('rice','egg20'):
        result=run({'scenario':scenario},kit)
        assert result['ok'],result
        assert result['quoted_unit']==result['signed_unit'],result
        assert all(result['payload_fields'].values()),result
        assert result['fake_sign_calls']==1,result
