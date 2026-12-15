def test(run, kit):
    assert run({}, kit)['status'] == 'TEST_NO_SIDE_EFFECT'
    assert run({'mandate_id':'x','max_tokrw':100,'go':True}, kit)['status'] == 'TEST_NO_SIDE_EFFECT'
