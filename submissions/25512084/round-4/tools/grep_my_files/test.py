def test(run, kit):
    os_ok = True
    r = run({'pattern': 'def run', 'paths': ['tools/merchant_agent/logic.py'], 'width': 20}, kit)
    assert isinstance(r, dict), r
    assert 'matches' in r, r
    r2 = run({'pattern': 'zzzz_not_found_zzzz', 'paths': ['tools/merchant_agent/logic.py']}, kit)
    assert r2['returned'] == 0, r2
    r3 = run({'pattern': '..'}, kit)
    assert isinstance(r3, dict)
    return True
