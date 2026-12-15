import re


class R:
    def __init__(self, code, body, headers=None):
        self.status_code = code
        self._b = body
        self.headers = headers or {}
        self.text = str(body)

    def json(self):
        return self._b


def test(run, kit):
    g = run.__globals__
    name = str(kit.name)
    cfg = {'now': 1000}
    store = {}
    units = [
        {'sku': 'S1', 'name': '[농장] 신선 계란 10구', 'grade': 'A', 'list_price': 10000, 'expires': 5000},
        {'sku': 'S2', 'name': '오뚜기 진라면 5개입', 'grade': 'B', 'list_price': 5000},
        {'sku': 'S3', 'name': '서울 우유 1L', 'grade': 'A', 'list_price': 3000, 'expires': 900},
        {'sku': 'S4', 'name': '전통 약과 300g', 'grade': 'expired', 'list_price': 4000},
        {'sku': 'S5', 'name': '스텐 휴지통 10L', 'grade': 'A', 'list_price': 9000},
    ]
    prices = {'S1': 8000, 'S2': 4500, 'S3': 1000, 'S4': 2000}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/inventory'):
                b = {'units': units}
                if cfg['now'] is not None:
                    b['now'] = cfg['now']
                return R(200, b)
            if url.endswith('/api/restock'):
                return R(500, {})
            if url.endswith('/api/ledger'):
                return R(200, {'entries': [{'seq': 7, 'kind': 'settle', 'shop': name}, {'seq': 8, 'kind': 'supply', 'shop': name}]})
            return R(404, {})

        @staticmethod
        def post(url, **kw):
            return R(201, {'post': {'id': 52}})

    g['httpx'] = H
    g['_load_prices'] = lambda: dict(prices)
    g['_load_state'] = lambda: dict(store)
    g['_save_state'] = lambda s: store.update(s) or True

    out = run({'dry_run': True, 'opening': '오늘 입고'}, kit)
    assert out['ok'], out
    t = out['text']
    assert len(t) <= 240
    found = re.findall(r' ([ABC]) (\d+) \(정가 (\d+)(?:, -(\d+)%)?\)', t)
    assert len(found) == 2, t
    asks = set(prices.values())
    for gr, ask, lst, pct in found:
        ask, lst = int(ask), int(lst)
        assert ask in asks
        assert int(pct or 0) == round((lst - ask) * 100 / lst)
    assert '계란' in t and '라면' in t
    assert '우유' not in t and '약과' not in t and '휴지통' not in t
    assert t.index('계란') < t.index('라면')

    assert not run({'proof': '어제 3건 판매', 'dry_run': True}, kit)['ok']
    assert not run({'proof': '판매 인증', 'refs': [8], 'dry_run': True}, kit)['ok']
    ok = run({'proof': '판매 인증', 'refs': [7], 'dry_run': True}, kit)
    assert ok['ok'] and '판매 인증' in ok['text'], ok

    p = run({}, kit)
    assert p['ok'] and p['post_id'] == 52 and isinstance(p['text'], str), p
    again = run({}, kit)
    assert not again['ok'] and again.get('wait_sec'), again
    cfg['now'] = 2000
    same = run({}, kit)
    assert not same['ok'] and 'same' in same['error'], same
    cfg['now'] = None
    nn = run({'opening': '새 공지'}, kit)
    assert not nn['ok'] and 'market time' in nn['error'], nn
