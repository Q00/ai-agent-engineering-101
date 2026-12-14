def test(run, kit):
    import json
    namespace = run.__globals__
    original = namespace['BOOK']

    class MockBook:
        def read_text(self, *, encoding):
            return json.dumps({'legacy': {'u-held': {'status': 'settlement_pending', 'until': 1, 'checkout_jwt': 'mock-secret'}}, 'current': [{'unit': 'u-sku', 'payload': {'item': 'GTEST', 'iat': 2}, 'order': 'mock-order'}], 'unrelated': {'unit': 'u-other', 'sku': 'GOTHER', 'until': 3}})

    namespace['BOOK'] = MockBook()
    try:
        result = run({'sku': 'GTEST', 'units': ['u-held']}, kit)
        assert result['ok']
        by_unit = {row['unit']: row for row in result['rows']}
        assert set(by_unit) == {'u-held', 'u-sku'}
        assert by_unit['u-held']['status'] == 'settlement_pending'
        assert by_unit['u-held']['has_checkout'] and not by_unit['u-held']['sku_match']
        assert by_unit['u-sku']['issued_at'] == 2 and by_unit['u-sku']['has_order']
        assert 'mock-secret' not in str(result) and 'mock-order' not in str(result)
        assert run({'sku': 'GUNKNOWN'}, kit)['rows'] == []
    finally:
        namespace['BOOK'] = original
    return {'ok': True}
