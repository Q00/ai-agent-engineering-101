import json
import os


class World:
    def __init__(self, base, opens, closes, confirm_status=200):
        self.t = 0.0
        self.base = base
        self.opens = opens
        self.closes = closes
        self.confirm_status = confirm_status
        self.quotes = []
        self.confirms = []
        self.pays = []
        self.n = 0

    def now(self):
        return self.base + self.t

    def is_open(self):
        return self.opens <= self.now() < self.closes

    def req(self, kit, method, path, body=None, token=None):
        if path == '/api/restock':
            return 200, {'now': self.now(), 'open': self.is_open(), 'opens_at': self.opens, 'closes_at': self.closes}
        if path == '/api/chain':
            return 200, {'credit_wei': 10}
        if path == '/api/supply' and body and 'quote' in body:
            with open('stock_payments.json', encoding='utf-8') as f:
                d = json.load(f)
            rec = d['quotes'].get(body['quote'])
            assert rec and rec.get('tx_hash') == body['tx_hash'], 'confirmed before recorded'
            self.confirms.append((body['quote'], self.now()))
            return self.confirm_status, {'ok': self.confirm_status == 200}
        if path == '/api/supply':
            if not self.is_open():
                return 429, {'wait': 3600, 'opens_at': self.opens + 3600}
            if self.quotes:
                assert self.t - self.quotes[-1] >= 10, 'quotes too close'
            self.n += 1
            self.quotes.append(self.t)
            price = 1000 * body['qty']
            return 402, {'quote': 'q%d' % self.n, 'price': price, 'pay': {'to': '0xabc', 'wei': price * 10, 'data': '0x'}}
        return 404, {}

    def pay(self, kit, to, wei, data):
        self.pays.append(wei)
        self.t += 2
        return '0x' + '0' * 64


def install(g, w):
    g['_mono'] = lambda: w.t

    def sl(s):
        w.t += max(0, s)
    g['_sleep'] = sl
    g['_req'] = w.req
    g['_pay'] = w.pay


def wr(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def rd(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def body(run, kit, g):
    wr('stock_payments.json', {'quotes': {}})
    wr('prices.json', {})
    w = World(1000, 1000, 1035)
    install(g, w)
    plan = [{'sku': 'S1', 'qty': 25}, {'sku': 'S2', 'qty': 2}, {'sku': 'S3', 'qty': 2}, {'sku': 'S4', 'qty': 2}, {'sku': 'S5', 'qty': 2}]
    r = run({'plan': plan}, kit)
    assert r['ok'] is True, r
    assert len(w.quotes) == 4, (w.quotes, r)
    assert all(b - a >= 10 for a, b in zip(w.quotes, w.quotes[1:])), w.quotes
    assert len(w.pays) == 4
    assert 'S5' in r['not_reached'], r
    assert [b['status'] for b in r['bought']] == ['confirmed'] * 4, r
    assert w.confirms and all(t >= 1035 for _, t in w.confirms), w.confirms
    assert r['qty_clamped'] == [{'sku': 'S1', 'asked': 25, 'qty': 20}], r
    assert r['spent'] == 20000 + 6000, r
    p = rd('prices.json')['prices']
    assert p['S1']['qty'] == 20 and p['S1']['ask'] >= p['S1']['floor'], p
    assert r['unconfirmed'] == []

    wr('stock_payments.json', {'quotes': {'q_x': {'quote': 'q_x', 'sku': 'S9', 'qty': 2, 'credits': 2000, 'tx_hash': '0x1', 'paid_at': 1}}})
    wr('prices.json', {})
    w = World(5000, 5200, 5300)
    install(g, w)
    r = run({'plan': [{'sku': 'S1', 'qty': 1}]}, kit)
    assert r['ok'] is False and r['opens_in'] >= 190, r
    assert w.quotes == [] and w.pays == [], (w.quotes, w.pays)
    assert [c[0] for c in w.confirms] == ['q_x'], w.confirms
    assert r['unconfirmed'] == [], r
    r = run({'plan': [{'sku': 'S1', 'qty': 1}]}, kit)
    assert [c[0] for c in w.confirms] == ['q_x'], 'confirmed twice'
    assert rd('prices.json')['prices']['S9']['qty'] == 2, 'applied twice'

    wr('stock_payments.json', {'quotes': {'q_y': {'quote': 'q_y', 'sku': 'S8', 'qty': 1, 'credits': 900, 'tx_hash': '0x2', 'paid_at': 1}}})
    w = World(5000, 5200, 5300, confirm_status=500)
    install(g, w)
    r = run({'plan': [{'sku': 'S1', 'qty': 1}]}, kit)
    assert isinstance(r['unconfirmed'], list) and isinstance(r['unconfirmed'][0], dict), r
    assert [u['quote'] for u in r['unconfirmed']] == ['q_y'], r
    assert w.pays == []

    ap = g['apply_price']
    pr = {}
    ap(pr, 'X', 2, 2000)
    f1 = pr['prices']['X']['floor']
    ap(pr, 'X', 2, 1000)
    e = pr['prices']['X']
    assert e['floor'] >= f1, e
    assert e['max_cost'] == 1000 and e['unit_cost'] == 750 and e['qty'] == 4, e
    assert e['ask'] >= e['floor'], e
    pr2 = {'price_book': {}}
    ap(pr2, 'Y', 1, 500)
    assert pr2['price_book']['Y']['floor'] == pr2['prices']['Y']['floor']


def test(run, kit):
    g = run.__globals__
    files = ['stock_payments.json', 'prices.json']
    backup = {}
    for f in files:
        if os.path.exists(f):
            with open(f, encoding='utf-8') as h:
                backup[f] = h.read()
        else:
            backup[f] = None
    saved = {k: g[k] for k in ('_mono', '_sleep', '_req', '_pay')}
    try:
        body(run, kit, g)
    finally:
        for k, v in saved.items():
            g[k] = v
        for f, c in backup.items():
            if c is None:
                if os.path.exists(f):
                    os.remove(f)
            else:
                with open(f, 'w', encoding='utf-8') as h:
                    h.write(c)
