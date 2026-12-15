def test(run, kit):
    from logic import describe, expiry_text, keywords, price

    assert run({'text': '환불 문의'}, kit) == {'defer': True}
    assert run({'text': 'REFUND'}, kit) == {'defer': True}
    assert '두부' in keywords('두부와 된장 있어요')
    assert '치약' in keywords('치약을 찾습니다')
    assert '2026-12-03 12:02 KST' in expiry_text(1796266960, 1796195078)
    assert expiry_text(None, 0) == '해당 없음'
    egg = {'sku': 'Gab7c8b3d', 'list_price': 12900, 'name': '계란', 'grade': 'C'}
    assert describe(egg, 0)['price'] == price(egg) == 7490
    assert price({'sku': 'G159be1f8', 'list_price': 3950}) == 2400
    assert price({'sku': 'G0caa1d99', 'list_price': 11900}) == 11900
