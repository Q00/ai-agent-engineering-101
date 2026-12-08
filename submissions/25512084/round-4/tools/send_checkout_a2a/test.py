def test(run, kit):
    assert run({}, kit)['ok'] is False
    assert run({'card_url': 'http://x', 'sku': 'G1', 'grade': 'Q', 'price': 10}, kit)['ok'] is False
    assert run({'card_url': 'http://x', 'sku': 'G1', 'grade': 'C', 'price': 0}, kit)['ok'] is False
