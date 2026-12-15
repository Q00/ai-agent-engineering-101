import json


class R:
    def __init__(self, code, body):
        self.status_code = code
        self._b = body
        self.text = str(body)

    def json(self):
        return self._b


def test(run, kit):
    g = run.__globals__
    inv = {'units': [
        {'sku': 'G09f9e9c3', 'name': '농심 라면 5입', 'grade': 'A', 'cost': 13585, 'list_price': 22900},
        {'sku': 'G09f9e9c3', 'name': '농심 라면 5입', 'grade': 'B', 'cost': 13585, 'list_price': 22900},
        {'sku': 'G1243f9e5', 'name': '곤약', 'grade': 'A', 'cost': 6788, 'list_price': 15000, 'status': 'sold'},
        {'sku': 'G999', 'name': '기타', 'grade': 'A', 'cost': 1000, 'list_price': 2000},
    ]}

    class H:
        @staticmethod
        def get(url, **kw):
            return R(200, inv)

    g['httpx'] = H
    out = run({}, kit)
    assert out['ok'], out
    assert 'G09f9e9c3' in out['skus'], out
    assert 'G1243f9e5' not in out['skus'], out
    assert 'G999' in out['missing'], out
    p = json.load(open('prices.json', encoding='utf-8'))
    assert p['G09f9e9c3']['ask'] == 19400, p
    assert p['G09f9e9c3']['floor'] < p['G09f9e9c3']['ask'], p
    assert p['G09f9e9c3']['grade_now'] == 'A', p
