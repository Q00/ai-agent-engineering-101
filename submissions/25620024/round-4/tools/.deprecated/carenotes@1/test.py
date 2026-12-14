def test(run, kit):
    g = run.__globals__
    assert g['spec_gap']('우포 계란 60구는 재고가 없고', '한계란 유정란 20구') == '60구 / 20구'
    assert g['spec_gap']('계란 20구를 찾았는데', '한계란 유정란 20구') is None and g['spec_gap']('계란 있나요', '한계란 유정란 20구') is None
    assert run({'customer': '처음 온 손님-zz'}, kit) == {'ok': True, 'open_notes': []}
