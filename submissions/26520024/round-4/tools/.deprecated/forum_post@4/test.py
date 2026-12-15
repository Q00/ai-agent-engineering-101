NOW = 1795682000


def test(run, kit):
    g = run.__globals__
    collect, build_text = g['collect'], g['build_text']
    units = [
        {'sku': 'G159be1f8', 'unit': 'u1', 'grade': 'C', 'name': '[반찬천국] 취나물', 'category': '반찬', 'list_price': 3900, 'expires_at': NOW + 40 * 3600},
        {'sku': 'G159be1f8', 'unit': 'u2', 'grade': 'A', 'name': '[반찬천국] 취나물', 'category': '반찬', 'list_price': 3900, 'expires_at': NOW + 90 * 3600},
        {'sku': 'G159be1f8', 'unit': 'u3', 'grade': 'C', 'name': '[반찬천국] 취나물', 'category': '반찬', 'list_price': 3900, 'expires_at': NOW + 3 * 3600},
        {'sku': 'Ga6acb15a', 'unit': 'u4', 'grade': 'C', 'name': '광천 김 전장 10매', 'category': '건어물', 'list_price': 9000, 'expires_at': NOW + 300000},
        {'sku': 'G0011e806', 'unit': 'u5', 'grade': 'C', 'name': '우유 24팩', 'category': '유제품', 'list_price': 23230, 'expires_at': NOW + 90000},
        {'sku': 'G00c60e91', 'unit': 'u6', 'grade': 'B', 'name': '원두 커피 200g', 'category': '커피', 'list_price': 9000, 'expires_at': NOW + 900000},
        {'sku': 'G512d2147', 'unit': 'u7', 'grade': 'B', 'name': '토장 500g', 'category': '장류', 'list_price': 3000, 'expires_at': NOW + 900000}]
    prices = {'G159be1f8': {'u1': {'ask': 1813, 'clr': False}, 'u2': {'ask': 2900, 'clr': False}, 'u3': {'ask': 1600, 'clr': False}},
              'Ga6acb15a': {'u4': {'ask': 6500, 'clr': False}},
              'G0011e806': {'u5': {'ask': 10305, 'clr': False}},
              'G00c60e91': {'u6': {'ask': 6130, 'clr': True}},
              'G512d2147': {'u7': {'ask': 1400, 'clr': False}}}
    items = collect(units, prices, NOW)
    got = {e['unit'] for e in items}
    assert got == {'u1', 'u4'}, got
    text, used = build_text(items)
    assert isinstance(text, str) and len(text) < 240, text
    assert text.endswith('말 걸면 첫 답에 결제 링크.')
    assert '[반찬천국] 취나물 C 1813 (정가 3900' in text, text
    assert '우유' not in text and '커피' not in text and '토장' not in text
    for e in used:
        assert e['sku'] in g['ALLOW']
    long = [dict(items[0], sku='G159be1f8', name='가' * 120), dict(items[1], name='나' * 120)]
    t2, u2 = build_text(long)
    assert t2 is None or len(t2) < 240
    t3, u3 = build_text([])
    assert t3 is None and u3 == []
    t4, _ = build_text([dict(items[0], sku='G0011e806')])
    assert t4 is None
