def test(run, kit):
    r = run({'to': '0x4e2d971dda83239e156fd7f1082c73fbf037367a', 'wei': '15927000000000000000', 'ref_tx': '0x' + 'ab' * 32}, kit)
    assert r['ok'] and r['tx'].startswith('0x'), r
    assert not run({'to': 'x', 'wei': 1, 'ref_tx': '0x' + 'ab' * 32}, kit)['ok']
    assert not run({'to': '0x4e2d971dda83239e156fd7f1082c73fbf037367a', 'wei': 'q', 'ref_tx': '0x' + 'ab' * 32}, kit)['ok']
