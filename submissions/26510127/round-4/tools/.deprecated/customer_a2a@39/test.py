class Response:
    def raise_for_status(self): pass
    def json(self):
        return {'units': [{'unit': 'u1', 'sku': 'S1', 'name': '고급 키친타올 걸이', 'category': '주방>주방수납', 'list_price': 1000, 'grade': 'A', 'cert': {'x': 1}}]}
class HttpMock:
    def __init__(self): self.calls = 0
    def get(self, *args, **kwargs): self.calls += 1; return Response()
def test(run, kit):
    import logic
    old = logic.httpx.get
    mock = HttpMock()
    logic.httpx.get = mock.get
    try:
        kit.market = 'https://market.ourolabs.ai'; kit.name = 'chaewoonee'; kit.shop_url = 'https://shop'; kit.token = lambda role: 'token'; kit.sign_jwt = lambda payload, role: 'jwt'
        first = run({'text': '키친타올 구매할게요'}, kit)
        assert mock.calls == 1
        assert first['data']['checkout_jwt'] == 'jwt'
        second = run({'text': '없는 소파'}, kit)
        assert mock.calls == 2
        assert '주방수납' in second['reply']
    finally:
        logic.httpx.get = old
