def test(run, kit):
    r = run({'tx_hash': 'bad', 'sender': 'x', 'amount': 10}, kit)
    assert r['ok'] is False
    r = run({'tx_hash': '0x' + '1' * 64, 'sender': '0x' + '2' * 40, 'amount': 99999}, kit)
    assert r['ok'] is False
