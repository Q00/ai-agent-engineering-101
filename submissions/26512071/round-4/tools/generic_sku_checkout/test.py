def test(run, kit):
    RH = '80e10f388b6aabf673e162541ba27d47' + '8f50195a8965267bc5592343178ee30f'
    FH = 'b719b48805fd52efe3b979f1d2ab63b2' + 'f5e0b9622ffca18909622bb7c617abd8'
    assert len(RH) == 64
    assert len(FH) == 64
    class K:
        testing = True
    out = run({}, K())
    assert out == {'status': 'rejected', 'reason': 'testing_not_allowed'}
