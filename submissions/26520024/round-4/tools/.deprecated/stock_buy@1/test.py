import json
import types

NOW = 1795520600


class R:
    def __init__(self, b, code=200):
        self.status_code = code
        self._b = b

    def json(self):
        return self._b


class Net:
    def __init__(self, is_open=True, closes=NOW + 150, quote_body=None, confirm_cost=1000, chain=True):
        self.is_open = is_open
        self.closes = closes
        self.quote_body = quote_body
        self.confirm_cost = confirm_cost
        self.chain = chain

    def get(self, url, headers=None, timeout=None, **kw):
        if url.endswith('/api/restock'):
            return R({'now': NOW, 'open': self.is_open, 'opens_at': NOW - 10, 'closes_at': self.closes})
        if url.endswith('/api/chain'):
            return R({'credit_wei': 1000}) if self.chain else R({}, 404)
        return R({}, 404)

    def post(self, url, json=None, headers=None, timeout=None, **kw):
        if 'quote' in json and 'tx_hash' in json:
            return R({'ok': True, 'unit_cost': self.confirm_cost, 'qty': 1})
        qb = dict(self.quote_body or {'price': 5000})
        qb.setdefault('quote', 'q-' + json['sku'])
        qb.setdefault('pay', {'to': '0xabc', 'wei': 5000 * 1000, 'data': '0x01'})
        return R(qb, 402)


class Kit:
    market = 'https://m.test'
    testing = True

    def __init__(self):
        self.paid = []

    def token(self, role):
        return 'tok'

    def pay(self, to, wei, data, role='buyer'):
        self.paid.append((to, wei, data, role))
        return '0x' + 'ab' * 32


def test(run, kit):
    g = run.__globals__
    store = {}
    saved = (g['httpx'], g['_load'], g['_save'])
    g['_load'] = lambda p, d: json.loads(json.dumps(store.get(p, d)))
    g['_save'] = lambda p, o: store.__setitem__(p, json.loads(json.dumps(o))) or True
    try:
        k = Kit()
        # window closed
        g['httpx'] = types.SimpleNamespace(**{'get': Net(is_open=False).get, 'post': Net().post})
        r = run({'plan': [{'sku': 'A', 'qty': 2}]}, k)
        assert r['ok'] is False and 'closed' in r['reason'] and not k.paid
        # closing within 60 s
        n = Net(closes=NOW + 30)
        g['httpx'] = types.SimpleNamespace(get=n.get, post=n.post)
        r = run({'plan': [{'sku': 'A', 'qty': 2}]}, k)
        assert r['ok'] is False and not k.paid
        # bad qty
        n = Net()
        g['httpx'] = types.SimpleNamespace(get=n.get, post=n.post)
        assert run({'plan': [{'sku': 'A', 'qty': 21}]}, k)['ok'] is False
        # normal 402 flow
        r = run({'plan': [{'sku': 'A', 'qty': 1}]}, k)
        assert r['ok'] and r['results'][0]['status'] == 'confirmed', r
        assert k.paid[0][:2] == ('0xabc', 5000000) and k.paid[0][3] == 'shop'
        assert store['stock_payments.json']['q-A']['status'] == 'confirmed'
        pa = store['prices.json']['A']
        assert pa['unit_cost'] == 1000 and pa['floor'] >= 1360 and pa['ask'] >= pa['floor']
        # same quote is not paid twice
        before = len(k.paid)
        run({'plan': [{'sku': 'A', 'qty': 1}]}, k)
        assert len(k.paid) == before
        # cheaper lot never lowers the floor and the old cost stays covered
        floor_old = store['prices.json']['A']['floor']
        n.confirm_cost = 400
        n.quote_body = {'price': 400, 'quote': 'q-A2', 'pay': {'to': '0xabc', 'wei': 400000, 'data': '0x'}}
        run({'plan': [{'sku': 'A', 'qty': 1}]}, k)
        pa = store['prices.json']['A']
        assert pa['floor'] >= floor_old and pa['qty'] == 2 and pa['unit_cost'] == 700
        # no price in the 402 body and wei above the cap: skipped, not paid
        n2 = Net(quote_body={'quote': 'q-big', 'pay': {'to': '0xabc', 'wei': 800000 * 1000, 'data': '0x'}})
        g['httpx'] = types.SimpleNamespace(get=n2.get, post=n2.post)
        before = len(k.paid)
        r = run({'plan': [{'sku': 'B', 'qty': 5}]}, k)
        assert r['results'][0]['status'] == 'skipped' and len(k.paid) == before, r
        # no price and no chain data: refuse to pay
        n3 = Net(chain=False, quote_body={'quote': 'q-nop', 'pay': {'to': '0xabc', 'wei': 1000, 'data': '0x'}})
        g['httpx'] = types.SimpleNamespace(get=n3.get, post=n3.post)
        r = run({'plan': [{'sku': 'C', 'qty': 1}]}, k)
        assert r['results'][0]['status'] == 'skipped' and len(k.paid) == before
        # cap counts across items: second item pushes the total over 700000
        n4 = Net(quote_body={'price': 400000, 'pay': {'to': '0xabc', 'wei': 400000000, 'data': '0x'}})
        g['httpx'] = types.SimpleNamespace(get=n4.get, post=n4.post)
        r = run({'plan': [{'sku': 'D', 'qty': 1}, {'sku': 'E', 'qty': 1}]}, k)
        st = [x['status'] for x in r['results']]
        assert st[0] == 'confirmed' and st[1] == 'skipped' and r['spent'] == 400000
    finally:
        g['httpx'], g['_load'], g['_save'] = saved
