def test(run,kit):
    rice=run({},kit)
    assert rice['ok'],rice
    egg=run({'scenario':'egg20'},kit)
    assert set(egg['checks'])=={'info','confirmation','idempotent','refusal','payload'},egg
    assert egg['checks']['refusal'] and egg['fake_sign_calls']<=1,egg
