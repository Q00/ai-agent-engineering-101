def test(run, kit):
    g = run.__globals__
    original = g['BOOK']
    class MockBook:
        def read_text(self, *, encoding):
            return '{"u-test":{"unit":"u-test","status":"settlement_pending","until":1,"payload":{"item":"GTEST","iat":0},"checkout_jwt":"mock"},"u-other":{"sku":"GOTHER"}}'
    g['BOOK'] = MockBook()
    try:
        result = run({'sku': 'GTEST'}, kit)
        assert result['ok'] and len(result['rows']) == 1
        row = result['rows'][0]
        assert row['status'] == 'settlement_pending' and row['until'] == 1
        assert row['has_checkout'] and 'mock' not in str(result)
        assert run({'sku': 'GUNKNOWN'}, kit)['rows'] == []
    finally:
        g['BOOK'] = original
    return {'ok': True}
