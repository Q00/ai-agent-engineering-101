import os
TO = '0x3b24df946e5e5435166B992aAF55917F0540C8A0'
WEI = 10378 * 10**15

def test(run, kit):
    assert kit.testing is True
    existed = os.path.exists('refund_done4.json')
    r = run({}, kit)
    assert os.path.exists('refund_done4.json') == existed
    if existed:
        return True
    assert r['to'] == TO and r['wei'] == WEI
    assert r['tx'] == '0x' + '0' * 64
    return True
