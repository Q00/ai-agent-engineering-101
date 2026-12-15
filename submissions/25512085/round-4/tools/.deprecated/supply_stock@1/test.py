def test(run, kit):
    result = run({'sku': 'testsku', 'qty': 21}, kit)
    assert result.get('ok') is False
    assert '1~20' in result.get('error', '')
