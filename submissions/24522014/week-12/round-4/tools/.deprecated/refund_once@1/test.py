def test(run, kit):
    r = run({}, kit)
    assert r.get('to') == '0x734c6779877041a1c61d4bc28de95e80246e1935', r
    assert r.get('wei') == 7235 * 10**15, r
    assert r.get('tx_in') == '0xe0054ae7fafc7cf28f915af06bea8ace0e797e2f19269f9a16e22c54ed3d7ca7', r
    assert r.get('sent') is False, r
    return True
