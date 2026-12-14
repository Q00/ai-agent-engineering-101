import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import httpx

def test(run, kit):
    assert kit.testing
    base = 'http://market.ourolabs.ai:62503'
    cp = '/.well-known/agent-card.json'
    ids = ['orders', 'wholesale', 'clearing', 'forum', 'board', 'bank']
    directory = {'entities': [{'id': i, 'card': base + '/entities/' + i + cp} for i in ids]}
    spec = {'method': 'GET', 'path': '/api/inventory', 'auth': 'shop token', 'returns': '{balance, start, bankruptcies_left, restock, surge, units: [{unit, sku, name, kind, cost, grade, expires_at, cert}]}'}
    mockkit = SimpleNamespace(testing=True, market=base, token=Mock(return_value='mock-secret'), sign=Mock(), sign_jwt=Mock(), pay=Mock())
    calls = []
    status = {}
    def handle(req):
        calls.append(req)
        assert req.method == 'GET' and str(req.url).startswith(base + '/')
        p = req.url.path
        assert req.headers.get('authorization') == ('Bearer mock-secret' if p == '/api/inventory' else None)
        if p in status:
            return httpx.Response(status[p], headers={'location': base + '/redirected'})
        if p == cp:
            return httpx.Response(200, json=directory)
        if p == '/entities/wholesale' + cp:
            return httpx.Response(200, json={'skills': [{'id': 'inventory', 'http': spec}]})
        if p == '/api/inventory':
            return httpx.Response(200, json={'units': [{'unit': 'u1', 'sku': 's1', 'name': '상품', 'kind': 'food', 'cost': 12, 'grade': 'A', 'expires_at': 123, 'cert': 'z'}]})
        return httpx.Response(200, json={'skills': []})
    client = httpx.Client
    root = Path('state/_test')
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root), patch.object(httpx, 'Client', side_effect=lambda **kw: client(transport=httpx.MockTransport(handle), **kw)):
        out = run({'op': 'cards'}, mockkit)
        assert len(calls) == 7 and out['directory']['entities'] == sorted(ids)
        assert next(e for e in out['entities'] if e['id'] == 'wholesale')['skills'][0]['path'] == '/api/inventory'
        mockkit.token.assert_not_called()
        out = run({'op': 'inventory'}, mockkit)
        assert out == {'units': [{'sku': 's1', 'name': '상품', 'category': 'food', 'grade': 'A', 'expires_at': 123, 'list_price': None}]}
        mockkit.token.assert_called_once_with('shop')
        spec['method'] = 'POST'
        assert run({'op': 'inventory'}, mockkit)['error'] == 'inventory_get_contract_required'
        spec['method'] = 'GET'
        for bad in ['http://example.invalid/card', 'http://market.ourolabs.ai:62504/card']:
            directory['entities'][1]['card'] = bad
            n = len(calls)
            assert run({'op': 'inventory'}, mockkit)['error'] == 'invalid_market_contract'
            assert len(calls) == n + 1
        directory['entities'][1]['card'] = base + '/entities/wholesale' + cp
        for code in [302, 503]:
            status[cp] = code
            n = len(calls)
            assert run({'op': 'cards'}, mockkit) == {'error': 'http_status', 'status': code}
            assert len(calls) == n + 1
        mockkit.sign.assert_not_called()
        mockkit.sign_jwt.assert_not_called()
        mockkit.pay.assert_not_called()
    return True
