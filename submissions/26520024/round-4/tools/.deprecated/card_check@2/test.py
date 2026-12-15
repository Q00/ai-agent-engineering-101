import json, base64


def _b(o):
    return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip('=')


class R:
    def __init__(self, code, body, headers=None):
        self.status_code = code
        self._b = body
        self.text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        self.headers = headers or {}

    def json(self):
        if isinstance(self._b, str):
            raise ValueError('nj')
        return self._b


def test(run, kit):
    g = run.__globals__
    base = str(kit.shop_url).rstrip('/')
    NOW = 1795525188
    good = {'item': 'G0213a185', 'task': 't-1', 'price': 19400, 'unit': 'u-1', 'currency': 'credits', 'claim': 'B', 'warranty_hours': 24, 'iat': NOW + 5}
    bad = {'item': '신라면', 'task': '', 'price': 15992.0, 'claim': 'Z', 'warranty_hours': 99, 'iat': NOW - 5000}
    state = {'payload': good, 'posted': []}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            assert url == base + '/.well-known/agent-card.json', url
            return R(200, {'name': 'shop'})

        @staticmethod
        def post(url, **kw):
            state['posted'].append(url)
            if url != base:
                return R(404, 'Not Found')
            assert kw['json']['method'] == 'message/send'
            jwt = _b({'alg': 'EIP191', 'typ': 'JWT'}) + '.' + _b(state['payload']) + '.sig'
            return R(200, {'jsonrpc': '2.0', 'id': 'cc', 'result': {'status': {'state': 'input-required', 'message': {'parts': [{'kind': 'text', 'text': '라면 있습니다'}]}}, 'artifacts': [{'parts': [{'kind': 'data', 'data': {'checkout_jwt': jwt}}]}]}})

    g['httpx'] = H
    out = run({}, kit)
    assert out['endpoint'] == base, out
    assert state['posted'] == [base]
    assert out['ok'] is True and out['card_ok'] is True, out
    assert out['status'] == 200 and out['reply'] == '라면 있습니다'
    assert out['jwt']['item'] == 'G0213a185'
    assert out['flags'] == [], out
    for k in ('ok', 'card_ok', 'endpoint', 'status', 'latency_ms', 'reply', 'state', 'data', 'jwt', 'flags', 'errors'):
        assert k in out

    state['payload'] = bad
    out = run({}, kit)
    for f in ('item_not_sku', 'price_not_int', 'task_bad', 'iat_skew', 'unit_missing', 'claim_bad', 'warranty_bad'):
        assert f in out['flags'], (f, out['flags'])

    class H2:
        @staticmethod
        def get(url, **kw):
            raise RuntimeError('down')

        @staticmethod
        def post(url, **kw):
            return R(404, 'Not Found')

    g['httpx'] = H2
    out = run({}, kit)
    assert out['ok'] is False and 'no_answer' in out['flags'] and out['endpoint'] == base
    json.dumps(out)
