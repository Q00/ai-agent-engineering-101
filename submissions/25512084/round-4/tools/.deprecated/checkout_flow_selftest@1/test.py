def test(run,kit):
    result=run({},kit)
    assert result['checks']['info'],result
    assert result['checks']['refusal'],result
    assert result['fake_sign_calls'] <= 1,result
