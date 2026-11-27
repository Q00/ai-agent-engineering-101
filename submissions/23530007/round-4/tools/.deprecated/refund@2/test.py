def test(run, kit):
    g = run.__globals__
    assert g['keccak256'](b'') == 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
    assert g['checksum']('0x5aaeb6053f3e94c9b9a09f33669435e7ef1beaed') == '0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed'
    assert g['checksum']('0xfb6916095ca1df60bb79ce92ce3ea74c37c5d359') == '0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359'
    r = run({'to': '0x4e2d971dda83239e156fd7f1082c73fbf037367a', 'wei': '15927000000000000000', 'ref_tx': '0x' + 'ab' * 32}, kit)
    assert r['ok'] and r['tx'].startswith('0x'), r
    assert not run({'to': 'x', 'wei': 1, 'ref_tx': '0x' + 'ab' * 32}, kit)['ok']
