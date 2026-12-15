def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert out.get('dry_run') is True
    assert out.get('to') == '0x3b24df946e5e5435166B992aAF55917F0540C8A0'
    assert out.get('wei') == str(10378 * 10**15)
    assert out.get('record') == 'refund_done3.json'
    return True
