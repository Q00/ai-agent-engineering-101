def test(run, kit):
    import sys, types
    class Response:
        def json(self):
            return {'inventory': [{'sku': 'S1', 'name': '좋은 커튼', 'category': '홈/커튼', 'unit_id': 'u1', 'grade': 'A', 'list_price': 1000, 'cert': 'c1'}]}
    sys.modules['httpx'] = types.SimpleNamespace(get=lambda *a, **k: Response())
    kit.market = 'https://market.ourolabs.ai'
    kit.name = 'chaewoonee'
    kit.shop_url = 'https://shop'
    kit.token = lambda role: 'token'
    kit.sign_jwt = lambda payload, role: 'jwt'
    first = run({'text': '커튼 얼마예요?'}, kit)
    assert 'S1' in first['reply'] and '600 credits' in first['reply'] and '전액 환불' in first['reply']
    second = run({'text': '커튼 결제할게요'}, kit)
    assert second['data']['checkout_jwt'] == 'jwt' and second['state'] == 'completed'
