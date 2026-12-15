def test(run, kit):
    """Offline: the market and the wallet are fakes; only logs/*.test.jsonl are written, and removed at the end."""
    import os, json
    g = run.__globals__
    assert run({'sku': 'x', 'qty': 0}, kit)['ok'] is False
    assert 'testing mode' in run({'sku': 'x', 'qty': 2}, kit)['error']

    ME = '0x' + 'ae' * 20
    chain, nonce = {}, {'latest': 5, 'pending': 5}          # a fake chain: tx by hash, the shop wallet's nonce

    def fake_rpc(method, params, timeout=None):
        if method == 'eth_getTransactionCount':
            n = nonce[params[1]]
            if isinstance(n, Exception): raise n
            return hex(n)
        if method == 'eth_getTransactionByHash':
            t = chain.get(params[0])
            if isinstance(t, Exception): raise t
            return t
        raise AssertionError(method)

    class Wallet:                               # a kit that pays (counted) and writes only the .test files
        testing, test_files = False, True

        def __init__(self, fail=None, gives=None):
            self.paid, self.fail, self.gives = [], fail, gives

        def token(self, role): return 't'

        def address(self, role): return ME.upper().replace('0X', '0x')     # checksum case: compared without case

        def pay(self, to, wei, data, role):
            self.paid.append((to, wei, data))
            if self.gives:                      # the RPC answered with another sender's hash: our tx never went out
                return self.gives
            h = '0x' + 'ab' * 32
            chain[h] = {'hash': h, 'from': ME, 'to': to.lower(), 'value': hex(wei), 'input': data}
            nonce['latest'] += 1; nonce['pending'] += 1
            if self.fail:
                raise self.fail
            return h

    INV = {'restock': {'open': True}, 'balance': 5000000, 'units': []}
    CAT = [{'sku': 'egg', 'kind': 'food', 'name': '계란 30구', 'category': '계란', 'list_price': 12000}]
    QUOTE = {'quote': 'q1', 'total': 9000, 'goods': 9000, 'storage': 0, 'forum_fees': 0, 'pay': {'to': '0x' + 'cd' * 20, 'wei': str(9000 * 10 ** 15), 'data': '0x' + 'ee' * 32},
             'units': [{'unit': 'u-1'}, {'unit': 'u-2'}]}
    confirms, ledger = [], []

    def fake_getj(c, url, headers=None, params=None):
        if url.endswith('/api/inventory'): return INV
        if url.endswith('/api/catalog'): return CAT
        if url.endswith('/api/supply-prices'): return {'surge': []}
        if url.endswith('/api/ledger'): return ledger
        raise AssertionError(url)

    def market(answers):
        def fake_post(c, url, obj, headers):
            if 'sku' in obj: return 402, QUOTE
            confirms.append(dict(obj))
            a = answers[min(len(confirms), len(answers)) - 1]
            if isinstance(a, Exception): raise a
            return a
        return fake_post

    # no confirm is started that could not finish before the deadline (the kit stops the tool at 180 s)
    late = g['confirm_supply'](lambda body: (_ for _ in ()).throw(AssertionError('sent')), 'q', '0x1', deadline=g['_clock']() + 10)
    assert not late['confirmed'] and late['attempts'] == 0
    saved = {k: g[k] for k in ('getj', 'post', 'rpc', '_sleep', 'break_even')}
    files = [g['pending_path'](Wallet()), g['sends_path'](Wallet())]
    assert all(f.endswith('.test.jsonl') for f in files)

    def clean():
        for f in files:
            if os.path.exists(f): os.remove(f)
        del confirms[:]
    try:
        g.update(getj=fake_getj, rpc=fake_rpc, _sleep=lambda s: None, break_even=lambda *a, **k: (10 ** 9, 'test'))
        # 0. 11/26: no sale-price cap (it had no 대표님 source) - a dear food goes to the quote and the break-even check
        CAT.append({'sku': 'rice', 'kind': 'food', 'name': '쌀 20kg', 'category': '곡물', 'list_price': 104900})
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        w = Wallet()
        r = run({'sku': 'rice', 'qty': 2}, w)
        assert r['ok'] and len(w.paid) == 1, r
        CAT.pop()
        clean()
        # 11/27: no 500,000-a-call cap (not a class hard limit; the kit default is 200,000 and permission.pay_limit sets it)
        CAT.append({'sku': 'beef', 'kind': 'food', 'name': '한우 세트', 'category': '정육', 'list_price': 435000})
        big = dict(QUOTE, quote='q-big', total=1200000, goods=1200000, pay=dict(QUOTE['pay'], wei=str(1200000 * 10 ** 15)))
        g['post'] = lambda c, url, obj, headers: (402, big) if 'sku' in obj else (200, {'units': ['u-1', 'u-2']})
        w = Wallet()
        r = run({'sku': 'beef', 'qty': 4}, w)
        assert r['ok'] and len(w.paid) == 1 and w.paid[0][1] == 1200000 * 10 ** 15, r
        CAT.pop()
        clean()
        # 11/30: a quote refused with 429 is asked once more after the market's wait; one payment, never two asks more
        asks, slept = [], []
        def q429(*seq):
            def fake_post(c, url, obj, headers):
                if 'sku' in obj:
                    asks.append(1)
                    return seq[min(len(asks), len(seq)) - 1]
                confirms.append(dict(obj))
                return 200, {'units': ['u-1', 'u-2']}
            return fake_post
        g['_sleep'] = slept.append
        g['post'] = q429((429, {'wait': 6.4}), (402, QUOTE))
        w = Wallet()
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert r['ok'] and len(asks) == 2 and len(w.paid) == 1 and slept == [6.9], (r, asks, slept)   # wait + 0.5 (review M3)
        clean(); del asks[:], slept[:]
        g['post'] = q429((429, {'wait': 1.0}), (429, {'wait': 1.0}), (402, QUOTE))     # 429 twice: one retry only
        w = Wallet()
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and r['status'] == 429 and r.get('asked_again_after_429') and len(asks) == 2 and not w.paid, r
        clean(); del asks[:], slept[:]
        g['post'] = q429((429, {'wait': 9}), (402, QUOTE))                             # over 8 s: not here (review M2)
        w = Wallet()
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and r['status'] == 429 and len(asks) == 1 and not slept and not w.paid, r
        clean(); del asks[:], slept[:]
        g['post'] = q429((503, {'wait': 1.0}), (402, QUOTE))                           # only a 429 is asked again (review M3)
        r = run({'sku': 'egg', 'qty': 2}, Wallet())
        assert r['status'] == 503 and len(asks) == 1 and not slept, r
        clean(); del asks[:], slept[:]
        g['post'] = q429((429, {'error': 'slow down'}), (402, QUOTE))                  # no wait given: as before
        r = run({'sku': 'egg', 'qty': 2}, Wallet())
        assert r['status'] == 429 and len(asks) == 1 and not slept, r
        clean(); del asks[:], slept[:]
        t0 = g['_clock']                                    # the wait counts against the time left (review M1)
        for gone, again in ((25, False), (20, True)):       # 150-25-6.5 = 118.5 < 120: no; 150-20-6.5 = 123.5: yes
            n = [0]
            def later(gone=gone, n=n):
                n[0] += 1
                return t0() + (0 if n[0] == 1 else gone)    # the call started `gone` s ago when the quote comes back
            g['_clock'] = later
            try:
                g['post'] = q429((429, {'wait': 6.0}), (402, QUOTE))
                r = run({'sku': 'egg', 'qty': 2}, Wallet())
            finally:
                g['_clock'] = t0
            assert len(asks) == (2 if again else 1) and bool(slept) == again, (gone, r, asks, slept)
            assert again or r['status'] == 429, r
            clean(); del asks[:], slept[:]
        g['_sleep'] = lambda s: None
        # 12/07 rank1 + 12/10 09:10 Cand 2: slow non-food goods are blocked (goods_slow_blocked); verified fast consumables
        # (Ge7c7a1f6, G2d703bf8) reach break-even and keep the break-even ceiling intact
        assert g['GOODS_FAST_SKUS'] == ('Ge7c7a1f6', 'G2d703bf8'), g['GOODS_FAST_SKUS']
        CAT.append({'sku': 'chair', 'kind': 'goods', 'name': '의자', 'category': '가구', 'list_price': 50000})
        CAT.append({'sku': 'Ge7c7a1f6', 'kind': 'goods', 'name': '크리넥스 24롤', 'category': '생활용품', 'list_price': 26500})
        CAT.append({'sku': 'G2d703bf8', 'kind': 'goods', 'name': '유한젠 멀티액션 과탄산 표백제 2kg', 'category': '생활용품', 'list_price': 24150})
        seen = []
        g['break_even'] = lambda *a, **k: (seen.append(k.get('kind')), (8999, 'test'))[1]
        g['post'] = market([(200, {'units': ['u-1']})])
        w = Wallet()
        r_slow = run({'sku': 'chair', 'qty': 2}, w)
        assert 'goods_slow_blocked' in r_slow['error'] and seen == [] and not w.paid, (r_slow, seen)
        r = run({'sku': 'Ge7c7a1f6', 'qty': 2}, w)
        assert 'break-even' in r['error'] and seen == ['goods'] and not w.paid, (r, seen)
        r_bl = run({'sku': 'G2d703bf8', 'qty': 2}, w)
        assert r_bl['error'] == 'quote exceeds break-even ceiling' and seen == ['goods', 'goods'] and not w.paid, (r_bl, seen)
        g['break_even'] = lambda *a, **k: (10 ** 9, 'test')
        g['post'] = market([(200, {'units': ['u-bl1', 'u-bl2']})])
        w_bl = Wallet()
        r_bl_ok = run({'sku': 'G2d703bf8', 'qty': 2}, w_bl)
        assert r_bl_ok['ok'] and len(w_bl.paid) == 1, r_bl_ok
        clean()
        CAT.append({'sku': 'svc', 'kind': 'service', 'name': '배달', 'category': '?', 'list_price': 5000})
        assert run({'sku': 'svc', 'qty': 1}, w)['error'] == 'food or goods only' and not w.paid
        del CAT[-4:]
        clean()
        # 1. confirm fails once (chain not readable), then the lot is handed over: one payment, same quote+tx
        g['post'] = market([(503, {'error': 'the chain cannot be read right now'}), (200, {'units': ['u-1', 'u-2']})])
        w = Wallet()
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert r['ok'] and r['confirm_attempts'] == 2 and len(w.paid) == 1, r
        assert confirms == [{'quote': 'q1', 'tx_hash': '0x' + 'ab' * 32}] * 2
        assert g['unconfirmed'](files[0]) == {} and g['latest'](files[0])['q1']['state'] == 'confirmed'
        # the market may hand the same quote out again: it is never paid twice
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and len(w.paid) == 1 and 'already paid' in r['error'], r
        rows = [json.loads(x) for x in open(files[1], encoding='utf-8')]      # intent, then the tx, in sends
        assert [('tx_hash' in x, x['order']) for x in rows] == [(False, 'q1'), (True, 'q1')], rows
        clean()
        # 2. it never goes through: paid once, the row stays open (WARNING), new purchases are blocked
        g['post'] = market([(503, {'error': 'x'})])
        w = Wallet()
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and r['paid_unconfirmed'] and len(w.paid) == 1 and len(confirms) == 5, r
        assert list(g['unconfirmed'](files[0])) == ['q1']
        blocked = run({'sku': 'egg', 'qty': 2}, w)
        assert not blocked['ok'] and blocked['unconfirmed'] == ['q1'] and len(w.paid) == 1
        # {confirm} retries only the confirm; the quote is gone (404) but the lot is in the public ledger -> confirmed
        ledger.append({'kind': 'supply', 'data': {'units': ['u-1', 'u-2'], 'tx_hash': '0x' + 'ab' * 32}})
        g['post'] = market([(404, {'error': 'no such quote'})])
        r = run({'confirm': 'q1'}, w)
        assert r['ok'] and len(w.paid) == 1, r
        assert g['unconfirmed'](files[0]) == {}
        del ledger[:]
        clean()
        # 3. the wallet raised after sending (timeout naming the tx): confirm with that tx, no second payment
        g['post'] = market([(200, {'units': ['u-1']})])
        w = Wallet(fail=TimeoutError('transfer 0x' + 'ab' * 32 + ' has no receipt after 90 s'))
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert r['ok'] and len(w.paid) == 1 and confirms[0]['tx_hash'] == '0x' + 'ab' * 32, r
        clean()
        # 4. the wallet raised with no tx: outcome unknown, the paying row blocks new purchases
        w = Wallet(fail=PermissionError('signer unreachable'))
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and confirms == [] and list(g['unconfirmed'](files[0])) == ['q1'], r
        assert run({'sku': 'egg', 'qty': 2}, w)['unconfirmed'] == ['q1'] and len(w.paid) == 1
        # the operator found the tx: {confirm, tx_hash} confirms it without paying; a wrong tx first does not stick
        assert not run({'confirm': 'q1', 'tx_hash': '0x12'}, w)['ok']
        g['post'] = market([(402, {'error': 'that transfer does not pay this quote'})])
        assert not run({'confirm': 'q1', 'tx_hash': '0x' + '11' * 32}, w)['ok']
        assert 'tx_hash' not in g['unconfirmed'](files[0])['q1']
        g['post'] = market([(200, {'units': ['u-1']})])
        del confirms[:]
        r = run({'confirm': 'q1', 'tx_hash': '0x' + 'cd' * 32}, w)
        assert r['ok'] and confirms[-1]['tx_hash'] == '0x' + 'cd' * 32 and len(w.paid) == 1, r
        assert g['unconfirmed'](files[0]) == {}
        clean()
        # 5. reverted on chain: no credits moved, recorded as failed, does not block
        w = Wallet(fail=RuntimeError('transfer 0x' + 'ef' * 32 + ' failed on chain'))
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and 'reverted' in r['error'] and confirms == [] and g['unconfirmed'](files[0]) == {}, r
        # the market hands the reverted quote out again: refused with the reason, still no payment
        assert 'reverted' in run({'sku': 'egg', 'qty': 2}, w)['error'] and len(w.paid) == 1
        clean()
        # 6. too little time left in the call: no payment at all
        clock = g['_clock']
        try:
            ticks = iter([0, 100] + [100] * 50)
            g['_clock'] = lambda: next(ticks)
            w = Wallet()
            r = run({'sku': 'egg', 'qty': 2}, w)
            assert not r['ok'] and 'too little time' in r['error'] and w.paid == [], r
        finally:
            g['_clock'] = clock
        # 7. the pending file cannot be written after paying: the confirm still runs
        append = g['append']

        def no_disk(path, row):
            if row.get('state') == 'unconfirmed': raise OSError('disk full')
            return append(path, row)
        try:
            g['append'], g['post'] = no_disk, market([(200, {'units': ['u-1']})])
            w = Wallet()
            r = run({'sku': 'egg', 'qty': 2}, w)
            assert r['ok'] and len(w.paid) == 1 and len(confirms) == 1, r
        finally:
            g['append'] = append
        clean()
        # 8. the break-even ceiling (대표님 02:25: 예상 판매가 > 원가+수수료); the balance only has to cover this lot and its gas
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        g['break_even'] = lambda *a, **k: (8999, 'test')
        r = run({'sku': 'egg', 'qty': 2}, Wallet())
        assert 'break-even' in r['error'] and r['max_goods'] == 8999 and 'retry' not in r, r   # no grades: no hint
        # owner-1202-0910 (#14522 tofu): a lot refused for its C units says the qty without them, when that passes
        mixed = dict(QUOTE, units=[{'unit': 'u-%d' % i, 'grade': gr} for i, gr in enumerate('ACBC')])
        g['post'] = lambda c, url, obj, headers: (402, mixed) if 'sku' in obj else (200, {'units': ['u-0']})
        for per2, hint in ((4600, True), (4400, False)):     # 2 of 4 at 9000/4 each = 4500
            g['break_even'] = lambda s, q, *a, per2=per2, **k: ((8999 if q == 4 else per2 if q == 2 else 0), 'test')
            w = Wallet()
            r = run({'sku': 'egg', 'qty': 4}, w)
            assert 'break-even' in r['error'] and r['max_goods'] == 8999 and not w.paid, r
            assert ('qty: 2}' in r.get('retry', '') and 'C 등급 2개' in r['retry']) == hint, (per2, r)
        one_ok = dict(QUOTE, units=[{'unit': 'u-%d' % i, 'grade': gr} for i, gr in enumerate('CCBC')])
        g['post'] = lambda c, url, obj, headers: (402, one_ok) if 'sku' in obj else (200, {'units': ['u-0']})
        g['break_even'] = lambda s, q, *a, **k: ((8999 if q == 4 else 10 ** 9), 'test')
        assert 'retry' not in run({'sku': 'egg', 'qty': 4}, Wallet())     # one unit left: the gas alone, no hint
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        g['break_even'] = lambda *a, **k: (9000, 'test')
        INV['balance'] = 9000 + 1000 - 1
        w = Wallet()
        assert 'does not cover' in run({'sku': 'egg', 'qty': 2}, w)['error'] and not w.paid
        INV['balance'] = 9000 + 1000                     # no cash is kept back for a next lot (11/26: no 대표님 source)
        w = Wallet()
        assert run({'sku': 'egg', 'qty': 2}, w)['ok'] and len(w.paid) == 1
        INV['balance'] = 5000000
        clean()
        # 9. 11/26: holding unsold units of the SKU does not stop a refill (the HELD_MAX rule had no 대표님 source)
        INV['units'] = [{'unit': 'h%d' % i, 'sku': 'egg'} for i in range(3)] + [{'unit': 'h9', 'sku': 'water'}]
        w = Wallet()
        r = run({'sku': 'egg', 'qty': 4}, w)
        assert r['ok'] and len(w.paid) == 1 and 'held' not in r, r
        INV['units'] = []
        clean()
        # 12/07 rank1: MAX_QTY=6 for long-shelf food (>=168h bundle buying), SHORT_SHELF_MAX_QTY=4 for <=48h food
        CAT.append({'sku': 'bread48', 'kind': 'food', 'name': '단팥빵 6개입', 'category': '식품>빵', 'list_price': 9900, 'shelf_hours': 48})
        CAT.append({'sku': 'rice720', 'kind': 'food', 'name': '새청무 쌀 5kg', 'category': '식품>쌀', 'list_price': 20900, 'shelf_hours': 720})
        w = Wallet()
        r_sh = run({'sku': 'bread48', 'qty': 5}, w)
        assert not r_sh['ok'] and '최대 4개' in r_sh['error'] and not w.paid, r_sh
        r_ok6 = run({'sku': 'rice720', 'qty': 6}, Wallet())
        assert r_ok6['ok'], r_ok6
        clean()
        assert 'qty must be 1 to 6' in run({'sku': 'egg', 'qty': 7}, Wallet())['error']
        assert 'qty must be 1 to 6' in run({'sku': 'egg', 'qty': 17}, Wallet())['error']
        del CAT[-2:]
        # the real break_even: unknown SKU -> list x0.6 rule; a unit about to expire -> nothing is worth paying
        be = saved['break_even']
        q = {'total': 9000, 'goods': 8000, 'storage': 900, 'forum_fees': 100, 'units': [{'expires_at': g['_clock']() + 1800}]}
        if os.path.exists('ops/price_ceiling.py'):      # the kit runs this test in the shop root
            from runpy import run_path
            m, src = be('not-a-sku', 2, q, 12000, g['_clock']())
            even = (12000 * 0.6 * 0.99 * 2 - 420 - 206) / 2                 # 12/07: normal sunk dues (1000 <= SUNK_DUES_CAP) excluded from single-lot break-even
            assert src.startswith('list') and abs(m - min(even - 300, even / 1.10) * 2) < 1e-6, (m, src)   # 11/30 margin-2040: + max(300, 10%)
            m_cap, _ = be('not-a-sku', 2, dict(q, storage=5000, forum_fees=0), 12000, g['_clock']())
            assert abs(m_cap - m) < 1e-6, (m_cap, m)                        # exact cap boundary (5000) still excluded
            m_big, _ = be('not-a-sku', 2, dict(q, storage=6000, forum_fees=0), 12000, g['_clock']())
            even_big = (12000 * 0.6 * 0.99 * 2 - 420 - 206 - 6000) / 2      # > SUNK_DUES_CAP (e.g. legacy 81k) still deducted
            assert abs(m_big - min(even_big - 300, even_big / 1.10) * 2) < 1e-6 and m_big < m, (m_big, m)
            mc, _ = be('not-a-sku', 2, dict(q, units=[{'grade': 'C'}, {'grade': 'C'}]), 12000, g['_clock']())
            assert mc < m, (mc, m)                      # owner-2215: a C unit is expected to sell under the B price
            sku = next(k for k, v in run_path('ops/price_ceiling.py')['DATA']['items'].items() if v[1] == 'food')   # 12/01: the first item can be goods (no expiry)
            assert be(sku, 2, q, 12000, g['_clock']())[0] == -1
            # owner-0910: no market median: list x 0.6 counts as one unit next to what our units of it brought.
            # 볼락 G65152ab6 11/30: one unit expired unsold (0), so the next lot is priced at (7,200 + 0) / 2.
            import io                                   # the forge sandbox allows no file writes: files in memory
            mem = {'sales': '', 'decisions': ''}

            def fake_open(path, *a, **k):
                if path in mem:
                    return io.StringIO(mem[path])
                raise OSError(path)
            paths = {k: g.get(k) for k in ('SALES_PATH', 'DECISIONS_PATH')}
            had_open = 'open' in g
            try:
                now = g['_clock']()
                g['SALES_PATH'], g['DECISIONS_PATH'], g['open'] = 'sales', 'decisions', fake_open
                buy = {'tool': 'buy_food_lot', 'ok': True, 'result': {'result': {'units': [
                    {'unit': 'u-x1', 'sku': 'not-a-sku', 'expires_at': now - 60},        # expired unsold: 0
                    {'unit': 'u-x2', 'sku': 'not-a-sku', 'expires_at': now + 3600}]}}}  # still held: left out
                mem['decisions'] = 'not json not-a-sku buy_food_lot\n' + json.dumps(buy) + '\n'
                far = dict(q, units=[{'expires_at': now + 86400}] * 2)
                m0, _ = be('not-a-sku', 2, far, 12000, now)                      # sales empty: 1 outcome (0); normal sunk dues (1000) excluded
                even = (3600 * 0.99 * 2 - 420 - 206) / 2
                assert abs(m0 - min(even - 300, even / 1.10) * 2) < 1e-6, m0
                mem['sales'] = json.dumps({'sku': 'not-a-sku', 'unit': 'u-x3', 'grade': 'B', 'amount': 10800,
                                             'ts': now}) + '\n'
                m1, _ = be('not-a-sku', 2, far, 12000, now)                      # a sold unit at 10,800 lifts it
                even = ((7200 + 0 + 10800) / 3 * 0.99 * 2 - 420 - 206) / 2
                assert abs(m1 - min(even - 300, even / 1.10) * 2) < 1e-6 and m1 > m0, (m1, m0)
                mem['sales'] += json.dumps({'sku': 'not-a-sku', 'unit': 'u-x1', 'grade': 'C', 'amount': 3000,
                                              'ts': now - 90}) + '\n'
                assert sorted(g['own_outcomes']('not-a-sku', now)) == [3000, 10800]   # sold before expiry: not 0
                g['DECISIONS_PATH'] = 'missing'
                assert g['own_outcomes']('not-a-sku', now) == []                  # unreadable: list x 0.6 as before
                g['DECISIONS_PATH'] = 'decisions'
                mem['sales'] = ''
                none = [k for k, v in run_path('ops/price_ceiling.py')['DATA']['items'].items()
                        if v[1] == 'food' and v[5] is None and v[3] and v[3] >= 72][:1]
                if none:                                                          # a priced SKU with no market median
                    for u in buy['result']['result']['units']:
                        u['sku'] = none[0]
                    mem['decisions'] = ''
                    cheap = dict(far, goods=100, units=[{'expires_at': now + 60 * 3600}] * 2)
                    a, _ = be(none[0], 2, cheap, 0, now)
                    mem['decisions'] = json.dumps(buy) + '\n'
                    b, _ = be(none[0], 2, cheap, 0, now)
                    assert b < a, (b, a)                                           # its unsold unit lowers the price
                    assert g['_basis'].get('outcomes') == 1, g['_basis']
            finally:
                g.update(paths)
                if not had_open:
                    g.pop('open', None)
        # rank1 안3 (12/08 17:20 approved): pace on C units. Real 72 h expiries to 12/08 17:20: 포기김치 Gee21123c lots of C at 26.3 h
        # left (our 7 d sales of it A 7 / B 66 / C 25, 5 expired); 연두부 Gd0204ca5 C lots at 38-44 h (7 d: B 9 / C 3, 4 expired).
        import io
        mem2 = {'sales': '', 'decisions': ''}

        def fake_open2(path, *a, **k):
            if path in mem2:
                return io.StringIO(mem2[path])
            raise OSError(path)
        paths2 = {k: g.get(k) for k in ('SALES_PATH', 'DECISIONS_PATH', 'run_path')}
        had_open2 = 'open' in g
        try:
            now = g['_clock']()
            g['SALES_PATH'], g['DECISIONS_PATH'], g['open'] = 'sales', 'decisions', fake_open2
            def sales_rows(sku, grades, start=0):
                rows, i = [], start
                for gr, n in grades.items():
                    for _ in range(n):
                        rows.append(json.dumps({'sku': sku, 'unit': 'u-%s-%d' % (sku, i), 'grade': gr, 'amount': 7000, 'ts': now - 3600 * (1 + i % 160)}))
                        i += 1
                return rows
            def buys(sku, n, exp_at):
                return json.dumps({'tool': 'buy_food_lot', 'ok': True, 'result': {'result': {'units': [
                    {'unit': 'e-%s-%d' % (sku, i), 'sku': sku, 'expires_at': exp_at} for i in range(n)]}}})
            mem2['sales'] = '\n'.join(sales_rows('Gee21123c', {'A': 7, 'B': 66, 'C': 25}) + sales_rows('Gd0204ca5', {'B': 9, 'C': 3})
                                      + [json.dumps({'sku': 'Gee21123c', 'unit': 'u-old', 'grade': 'C', 'amount': 5000, 'ts': now - 9 * 86400})]) + '\n'
            mem2['decisions'] = '\n'.join([buys('Gee21123c', 5, now - 3 * 86400), buys('Gd0204ca5', 4, now - 86400),
                                           buys('Gold', 3, now - 10 * 86400)]) + '\n'
            exp, by = g['own_pace']('Gee21123c', now)
            assert exp == 5 and by == {'A': 7, 'B': 66, 'C': 25}, (exp, by)            # the 9-day-old sale is outside 7 d
            assert g['own_pace']('Gold', now)[0] == 0                                   # expired 10 days ago: outside
            kim = [{'unit': 'k1', 'grade': 'C', 'expires_at': now + 26.3 * 3600}, {'unit': 'k2', 'grade': 'C', 'expires_at': now + 26.3 * 3600}]
            g['_basis'].clear()
            assert g['late_units']('Gee21123c', kim, ['C', 'C'], [], now) == set()      # none held: 2 <= 25/168 x 26.3 x 0.9 = 3.5
            ahead3 = [now + 20 * 3600] * 3                                              # 3 units of it held, expiring sooner
            assert g['late_units']('Gee21123c', kim, ['C', 'C'], ahead3, now) == {0, 1}
            assert g['_basis']['pace']['late'] == 2 and g['_basis']['pace']['ok'] == 0 and g['_basis']['pace']['expired_7d'] == 5, g['_basis']
            later = [now + 100 * 3600] * 3                                              # held units expiring later are not ahead
            assert g['late_units']('Gee21123c', kim, ['C', 'C'], later, now) == set()
            kimb = [dict(u, grade='B') for u in kim]
            assert g['late_units']('Gee21123c', kimb, ['B', 'B'], ahead3 * 10, now) == set()   # A/B units: never
            tofu = [{'unit': 't1', 'grade': 'C', 'expires_at': now + 38 * 3600}, {'unit': 't2', 'grade': 'B', 'expires_at': now + 60 * 3600}]
            g['_basis'].clear()
            assert g['late_units']('Gd0204ca5', tofu, ['C', 'B'], [], now) == {0}       # 3/168 x 38 x 0.9 = 0.6 < 1, even with none ahead
            assert g['_basis']['pace']['ok'] == 1, g['_basis']
            assert g['late_units']('Gd0204ca5', tofu, ['C', 'B'], None, now) == set()   # held not known: as before
            assert g['late_units']('G-none', tofu, ['C', 'B'], [], now) == set()        # no expiry in 7 d: as before
            g['DECISIONS_PATH'] = 'missing'
            assert g['late_units']('Gd0204ca5', tofu, ['C', 'B'], [], now) == set()     # unreadable: as before
            g['DECISIONS_PATH'] = 'decisions'
            # break_even: the late C unit is priced 0, nothing else changes (stub price_ceiling: ceiling = sell - 1,000)
            got = []
            def fake_pc(path):
                return {'DATA': {'items': {'Gd0204ca5': ['연두부', 'food', 4000, 168, False, 3500, 2200, 50, 90]},
                                 'fallback': {'sell_list_multiplier': 0.6}},
                        'quote': lambda d: (got.append(d['sell']), {'max_buy_cost': d['sell'] - 1000})[1]}
            g['run_path'] = fake_pc
            qt = {'total': 4400, 'goods': 4400, 'storage': 0, 'forum_fees': 0, 'units': tofu}
            m_before, _ = saved['break_even']('Gd0204ca5', 2, qt, 4000, now)
            m_after, _ = saved['break_even']('Gd0204ca5', 2, qt, 4000, now, held_exp=[])
            assert got[1] < got[0] and m_after < m_before, (got, m_before, m_after)
            assert g['_basis']['sells'][0] == 0 and g['_basis']['sells'][1] > 0 and g['_basis']['pace']['late'] == 1, g['_basis']
            saved['break_even']('Gd0204ca5', 1, dict(qt, goods=2200, units=tofu[1:]), 4000, now)
            saved['break_even']('Gd0204ca5', 1, dict(qt, goods=2200, units=tofu[1:]), 4000, now, held_exp=[])
            assert got[3] == got[2], got                                               # the B unit alone: priced as before
        finally:
            g.update(paths2)
            if not had_open2:
                g.pop('open', None)
        # run passes the held expiries of this SKU and, refused with late units, says how many fit (no other hint)
        seen_be = []
        def be_pace(s, q, *a, **k):                     # the lot of 2 is under the line with its late unit; 1 unit passes
            seen_be.append(k.get('held_exp'))
            if q == 2:
                g['_basis'].update(pace={'late': 1, 'ok': 1, 'expired_7d': 1, 'sold_7d': {}, 'held_ahead': 0, 'late_units': [1]})
                return 0, 'test'
            return 10 ** 9, 'test'
        prev_be, prev_units = g['break_even'], INV['units']
        INV['units'] = [{'unit': 'h1', 'sku': 'egg', 'expires_at': g['_clock']() + 7200}, {'unit': 'h2', 'sku': 'other', 'expires_at': 1}]
        try:
            g['break_even'] = be_pace
            g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
            w = Wallet()
            r = run({'sku': 'egg', 'qty': 2}, w)
            assert not r['ok'] and not w.paid and 'qty: 1' in r.get('retry', '') and '이익선은 그대로' in r['retry'], r
            assert seen_be[0] is not None and len(seen_be[0]) == 1, seen_be               # only this SKU's units
            assert r['expected']['pace']['late'] == 1, r
            del seen_be[:]                               # review M4: no hint when the rest would not pass either
            g['break_even'] = lambda s, q, *a, **k: (seen_be.append(q), g['_basis'].update(pace={'late': 1, 'ok': 1, 'late_units': [0]}), (0, 'test'))[2]
            r = run({'sku': 'egg', 'qty': 2}, Wallet())
            assert not r['ok'] and 'retry' not in r and seen_be == [2, 1], (r, seen_be)
        finally:
            INV['units'] = prev_units
            g['break_even'] = prev_be
            clean()
        g['append'](files[0], {'quote': 'q9', 'state': 'paying'})     # an operator 'resolved' row closes an open one
        g['append'](files[0], {'quote': 'q9', 'state': 'resolved'})
        assert g['unconfirmed'](files[0]) == {}
        clean()
        # 10. 11/28 02:42 q-563eb6ca50087949: kit.pay returned another wallet's tx (from 0x22d205a4.., value 0, to
        # 0x80040000..), our nonce stayed 204 (no credits moved). It was kept as our payment: the market refused it
        # (402 'the payer is not the order's buyer') and every later buy was blocked. Now the hash is read on chain.
        FOREIGN = '0x65b8a401' + '7' * 56
        chain[FOREIGN] = {'hash': FOREIGN, 'from': '0x22d205a4' + '0' * 32, 'to': '0x80040000' + '0' * 32, 'value': '0x0',
                          'input': '0x'}
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        # 10a. not ours and our nonce did not move (latest = pending = the intent's nonce): failed, nothing blocks
        n0 = dict(nonce)
        w = Wallet(gives=FOREIGN)
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and 'not ours' in r['error'] and r.get('foreign_tx') == FOREIGN and confirms == [], r
        assert 'paid_unconfirmed' not in r and len(w.paid) == 1 and nonce == n0
        row = g['latest'](files[0])['q1']
        assert row['state'] == 'failed' and row['foreign_tx'] == FOREIGN and 'tx_hash' not in row, row
        assert row['note'] == 'rpc returned a foreign tx; no credits moved' and row['nonce'] == n0['pending'], row
        assert row['nonce_now'] == row['nonce_later'] == [n0['pending']] * 2, row        # read twice, 10 s apart
        assert g['unconfirmed'](files[0]) == {}
        sends = [json.loads(x) for x in open(files[1], encoding='utf-8')]  # the foreign hash is not written as our send
        assert [x.get('nonce') for x in sends] == [n0['pending']] and not any('tx_hash' in x for x in sends), sends
        again = run({'sku': 'egg', 'qty': 2}, w)                         # the same quote again: refused, not paid
        assert not again['ok'] and 'no credits moved' in again['error'] and len(w.paid) == 1, again
        # the operator can still confirm a foreign 'failed' row with our own tx; the foreign hash itself is refused,
        # and a tx the market refuses keeps the row failed (it does not start blocking buys)
        refused = run({'confirm': 'q1', 'tx_hash': FOREIGN}, w)
        assert not refused['ok'] and 'foreign tx' in refused['error'] and confirms == [], refused
        g['post'] = market([(402, {'error': 'the payer is not the order\'s buyer'})])
        assert not run({'confirm': 'q1', 'tx_hash': '0x' + '11' * 32}, w)['ok']
        assert g['latest'](files[0])['q1']['state'] == 'failed' and g['unconfirmed'](files[0]) == {}
        del confirms[:]
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        r = run({'confirm': 'q1', 'tx_hash': '0x' + 'cd' * 32}, w)
        assert r['ok'] and confirms == [{'quote': 'q1', 'tx_hash': '0x' + 'cd' * 32}] and len(w.paid) == 1, r
        assert g['latest'](files[0])['q1']['state'] == 'confirmed'
        del confirms[:]
        q2 = dict(QUOTE, quote='q2', pay=dict(QUOTE['pay'], to='0x' + 'CD' * 20))       # the next quote is bought
        g['post'] = lambda c, url, obj, headers: (402, q2) if 'sku' in obj else (confirms.append(dict(obj)) or (200, {'units': ['u-1']}))
        w2 = Wallet()
        r = run({'sku': 'egg', 'qty': 2}, w2)
        assert r['ok'] and len(w2.paid) == 1 and confirms == [{'quote': 'q2', 'tx_hash': '0x' + 'ab' * 32}], r
        assert g['latest'](files[0])['q2']['state'] == 'confirmed'
        clean()
        # 10b. not ours and our nonce moved (a tx of ours may be out): outcome uncertain, the paying row blocks, no confirm
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        # 10a'. a node behind: the first nonce read is unmoved, the second (10 s later) shows ours -> not 'failed'
        reads = []

        def lagging(m, p, timeout=None):
            if m == 'eth_getTransactionCount':
                reads.append(p[1])
                if len(reads) == 4: nonce['pending'] += 1           # read 1 = intent, 2-3 = first pair: bump before the re-check
            return fake_rpc(m, p)
        g['rpc'], g['post'] = lagging, market([(200, {'units': ['u-1', 'u-2']})])
        n1 = dict(nonce)
        w = Wallet(gives=FOREIGN)
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and 'uncertain' in r['error'] and confirms == [], r
        row = g['latest'](files[0])['q1']
        assert row['state'] == 'paying' and row['nonce_now'] == [n1['pending']] * 2, row
        assert row['nonce_later'] == [n1['pending'], n1['pending'] + 1] and len(reads) == 5, (row, reads)
        g['rpc'] = fake_rpc
        nonce.update(n1)
        clean()
        for moved in ({'latest': nonce['latest'], 'pending': nonce['pending'] + 1},       # ours waits in the pool
                      {'latest': nonce['latest'] + 1, 'pending': nonce['pending'] + 1},   # ours is mined
                      {'latest': nonce['latest'], 'pending': OSError('rpc down')}):       # the nonce cannot be read
            nonce_before = dict(nonce)
            w = Wallet(gives=FOREIGN)
            real_pay = w.pay

            def pay_then_move(to, wei, data, role, real_pay=real_pay, moved=moved):
                h = real_pay(to, wei, data, role)
                nonce.update(moved)
                return h
            w.pay = pay_then_move
            r = run({'sku': 'egg', 'qty': 2}, w)
            assert not r['ok'] and 'uncertain' in r['error'] and r.get('foreign_tx') == FOREIGN and confirms == [], (moved, r)
            row = g['latest'](files[0])['q1']
            assert row['state'] == 'paying' and row['foreign_tx'] == FOREIGN and 'tx_hash' not in row, row
            blocked = run({'sku': 'egg', 'qty': 2}, w)
            assert not blocked['ok'] and blocked['unconfirmed'] == ['q1'] and len(w.paid) == 1, blocked
            nonce.update(nonce_before)
            clean()
        # the operator finds our real tx: {confirm, tx_hash} confirms it (the row has no tx_hash of its own)
        w = Wallet(gives=FOREIGN)
        real_pay = w.pay
        w.pay = lambda to, wei, data, role: (real_pay(to, wei, data, role), nonce.update(pending=nonce['pending'] + 1))[0]
        assert 'uncertain' in run({'sku': 'egg', 'qty': 2}, w)['error']
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        r = run({'confirm': 'q1', 'tx_hash': '0x' + 'cd' * 32}, w)
        assert r['ok'] and confirms[-1] == {'quote': 'q1', 'tx_hash': '0x' + 'cd' * 32} and len(w.paid) == 1, r
        assert g['unconfirmed'](files[0]) == {}
        nonce.update(latest=5, pending=5)
        clean()
        # 10c. from our wallet but not this payment (other payee or amount): uncertain, blocks, no confirm
        ODD = '0x' + '0d' * 32
        chain[ODD] = {'hash': ODD, 'from': ME, 'to': '0x' + '99' * 20, 'value': hex(9000 * 10 ** 15), 'input': '0x'}
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        w = Wallet(gives=ODD)
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and 'uncertain' in r['error'] and confirms == [] and list(g['unconfirmed'](files[0])) == ['q1'], r
        clean()
        # 10c'. from our wallet, same payee and amount, other data (an old payment of ours): not this payment
        STALE = '0x' + '5a' * 32
        chain[STALE] = {'hash': STALE, 'from': ME, 'to': '0x' + 'cd' * 20, 'value': hex(9000 * 10 ** 15), 'input': '0x' + 'ff' * 32}
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        w = Wallet(gives=STALE)
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and 'uncertain' in r['error'] and confirms == [], r
        assert g['latest'](files[0])['q1']['who'] == 'other' and 'tx_hash' not in g['latest'](files[0])['q1']
        assert 'not this payment' in r['error'] and 'nonce' not in r['error'], r
        # the operator may confirm an 'other' row with that hash (it is ours; the market decides)
        g['post'] = market([(402, {'error': 'that transfer does not pay this quote'})])
        assert 'foreign tx' not in str(run({'confirm': 'q1', 'tx_hash': STALE}, w).get('error'))
        assert confirms and confirms[-1] == {'quote': 'q1', 'tx_hash': STALE}
        clean()
        # 10c''. the input in another case and without 0x is the same payment
        SAME = '0x' + '5b' * 32
        chain[SAME] = {'hash': SAME, 'from': ME, 'to': '0x' + 'cd' * 20, 'value': hex(9000 * 10 ** 15), 'input': '0x' + 'EE' * 32}
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        w = Wallet(gives=SAME)
        assert run({'sku': 'egg', 'qty': 2}, w)['ok'] and confirms == [{'quote': 'q1', 'tx_hash': SAME}]
        clean()
        # time: no second lookup or nonce re-read that would eat the confirm's time or pass the kit's 180 s
        calls = []
        g['rpc'] = lambda m, p, timeout=None: calls.append(m) or fake_rpc(m, p)
        chain['0x' + '0f' * 32] = None
        assert g['whose_tx'](Wallet(), '0x' + '0f' * 32, '0x' + 'cd' * 20, 1, '0x', g['_clock']() + 20) is None
        assert calls == ['eth_getTransactionByHash'], calls
        del calls[:]
        late = g['not_ours'](Wallet(), 'q-late', FOREIGN, nonce['pending'], 'foreign', g['_clock']())
        assert 'uncertain' in late['error'] and g['latest'](files[0])['q-late']['nonce_later'] is None, late
        assert calls == ['eth_getTransactionCount'] * 2, calls
        g['rpc'] = fake_rpc
        clean()
        # 10d. the chain cannot say (lookup fails or no tx yet): the flow as before - the market checks the tx itself
        # 10d'. a mixed-up reply: the lookup for one hash answers another tx (here the foreign one) -> cannot say
        MIXED = '0x' + '6c' * 32
        chain[MIXED] = dict(chain[FOREIGN])
        g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
        r = run({'sku': 'egg', 'qty': 2}, Wallet(gives=MIXED))
        assert r['ok'] and confirms == [{'quote': 'q1', 'tx_hash': MIXED}], r
        clean()
        for lost in (None, OSError('rpc down')):
            GONE = '0x' + '0e' * 32
            chain[GONE] = lost
            g['post'] = market([(200, {'units': ['u-1', 'u-2']})])
            w = Wallet(gives=GONE)
            r = run({'sku': 'egg', 'qty': 2}, w)
            assert r['ok'] and confirms == [{'quote': 'q1', 'tx_hash': GONE}], (lost, r)
            clean()
        # 10e. a revert naming a foreign hash: failed (no credits moved) only while our nonce did not move
        w = Wallet()
        w.pay = lambda to, wei, data, role: (_ for _ in ()).throw(RuntimeError('transfer ' + FOREIGN + ' failed on chain'))
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and g['latest'](files[0])['q1']['state'] == 'failed' and g['unconfirmed'](files[0]) == {}, r
        clean()
        nonce.update(pending=nonce['pending'] + 1)
        r = run({'sku': 'egg', 'qty': 2}, w)
        assert not r['ok'] and 'uncertain' in r['error'] and list(g['unconfirmed'](files[0])) == ['q1'], r
        nonce.update(latest=5, pending=5)
        # 12/05 #1-push: RECENT_CAP=1.35 honors proven 24h realized prices (e.g. 0.80 x list) while LIST_SELL_CAP=0.85 caps outliers
        orig_own = g['own_prices']
        t_now = g['_clock']()
        try:
            g['own_prices'] = lambda sku, now_: {'A': (16720, True), 'B': (15700, True)}
            s_ok = g['expected_sells']('G08f8a849', [{'grade': 'A'}, {'grade': 'B'}], t_now, 720, 12300, list_price=20900)
            assert abs(s_ok[0] - 12300 * 1.35) < 1e-6 and abs(s_ok[1] - 15700) < 1e-6, s_ok
            g['own_prices'] = lambda sku, now_: {'A': (25000, True)}
            s_cap = g['expected_sells']('G08f8a849', [{'grade': 'A'}], t_now, 720, 18000, list_price=20900)
            assert abs(s_cap[0] - 20900 * 0.85) < 1e-6, s_cap
        finally:
            g['own_prices'] = orig_own
        clean()
        g['break_even'] = lambda *a, **k: (10 ** 9, 'test')
        # 12/07 rank1: food MAX_QTY=6, fast goods (Ge7c7a1f6) GOODS_MAX_QTY=4, slow goods blocked, high-ticket goods disabled
        assert not run({'sku': 'egg', 'qty': 7}, Wallet())['ok']
        q4f = dict(QUOTE, quote='q-four', units=[{'unit': f'u-{i}', 'grade': 'A'} for i in range(4)])
        g['post'] = lambda c, url, obj, headers: (402, q4f) if 'sku' in obj else (200, {'units': [f'u-{i}' for i in range(4)]})
        w = Wallet()
        r = run({'sku': 'egg', 'qty': 4}, w)
        assert r['ok'] and len(w.paid) == 1, r
        clean()
        # fast consumable goods (Ge7c7a1f6): qty 4 allowed, qty 5 refused
        CAT.append({'sku': 'Ge7c7a1f6', 'kind': 'goods', 'name': '크리넥스 24롤', 'category': '생활', 'list_price': 26500})
        r = run({'sku': 'Ge7c7a1f6', 'qty': 5}, Wallet())
        assert not r['ok'] and ('최대 4개' in r['error']), r
        q4 = dict(QUOTE, quote='q-tis', goods=60000, total=60000,
                  pay=dict(QUOTE['pay'], wei=str(60000 * 10 ** 15)),
                  units=[{'unit': f't-{i}', 'grade': 'A'} for i in range(4)])
        g['post'] = lambda c, url, obj, headers: (402, q4) if 'sku' in obj else (200, {'units': [f't-{i}' for i in range(4)]})
        w = Wallet()
        r = run({'sku': 'Ge7c7a1f6', 'qty': 4}, w)
        assert r['ok'] and len(w.paid) == 1, r
        CAT.pop()
        clean()
        # high-ticket goods (>= 50k cost / >= 80k list): blocked by goods_slow_blocked and HIGH_GOODS_MAX_HELD=0
        CAT.append({'sku': 'fridge', 'kind': 'goods', 'name': '삼성 냉장고 298L', 'category': '가전', 'list_price': 649000})
        r_sl = run({'sku': 'fridge', 'qty': 1}, Wallet())
        assert not r_sl['ok'] and 'goods_slow_blocked' in r_sl['error'], r_sl
        orig_fast = g['_goods_is_fast']
        try:
            g['_goods_is_fast'] = lambda sku, now: True
            r = run({'sku': 'fridge', 'qty': 2}, Wallet())
            assert not r['ok'] and '1개씩' in r['error'], r
            w = Wallet()
            r = run({'sku': 'fridge', 'qty': 1}, w)
            assert not r['ok'] and '동시 보유 상한(0개)' in r['error'] and not w.paid, r
        finally:
            g['_goods_is_fast'] = orig_fast
        CAT.pop()
        clean()
        # 12/07 cand1: refusal & success observability (storage, forum_fees, total, dues_applied, quoted_at) + SUNK_DUES_CAP
        g['break_even'] = saved['break_even']
        if os.path.exists('ops/price_ceiling.py'):
            q_sunk_ok = dict(QUOTE, quote='q-sunk-ok', goods=4000, storage=1500, forum_fees=200, total=5700,
                             pay=dict(QUOTE['pay'], wei=str(5700 * 10 ** 15)),
                             units=[{'unit': 'u-s1', 'grade': 'B', 'expires_at': g['_clock']() + 86400},
                                    {'unit': 'u-s2', 'grade': 'B', 'expires_at': g['_clock']() + 86400}])
            g['post'] = lambda c, url, obj, headers: (402, q_sunk_ok) if 'sku' in obj else (200, {'units': ['u-s1', 'u-s2']})
            w = Wallet()
            r = run({'sku': 'egg', 'qty': 2}, w)
            assert r['ok'] and r.get('storage') == 1500 and r.get('forum_fees') == 200 and r.get('total') == 5700, r
            assert r.get('dues_applied') == 0 and isinstance(r.get('quoted_at'), (int, float)), r
            clean()
            # Full total (goods + storage + forum_fees) must still be covered by wallet balance
            INV['balance'] = 5000
            r_low = run({'sku': 'egg', 'qty': 2}, Wallet())
            assert not r_low['ok'] and 'balance' in r_low['error'] and r_low.get('total') == 5700 and isinstance(r_low.get('quoted_at'), (int, float)), r_low
            INV['balance'] = 500000
            clean()
            # Huge accumulated dues (> SUNK_DUES_CAP, e.g. legacy 81,622 storage) stays in break_even and logs explicit dues fields
            q_sunk_big = dict(QUOTE, quote='q-sunk-big', goods=10288, storage=81622, forum_fees=0, total=91910,
                              pay=dict(QUOTE['pay'], wei=str(91910 * 10 ** 15)),
                              units=[{'unit': 'u-b1', 'grade': 'B', 'expires_at': g['_clock']() + 86400},
                                     {'unit': 'u-b2', 'grade': 'B', 'expires_at': g['_clock']() + 86400}])
            g['post'] = lambda c, url, obj, headers: (402, q_sunk_big) if 'sku' in obj else (200, {'units': ['u-b1', 'u-b2']})
            w = Wallet()
            r_big = run({'sku': 'egg', 'qty': 2}, w)
            assert not r_big['ok'] and r_big['error'] == 'quote exceeds break-even ceiling' and not w.paid, r_big
            assert r_big.get('storage') == 81622 and r_big.get('forum_fees') == 0 and r_big.get('total') == 91910, r_big
            assert r_big.get('dues_applied') == 81622 and isinstance(r_big.get('quoted_at'), (int, float)), r_big
            clean()
        # 12/07 I2 regression: NaN / Inf / bool total or goods must be refused before break-even/payment
        for bad_field, bad_val, exp_err in (
            ('total', float('nan'), 'unexpected quote format'),
            ('total', True, 'unexpected quote format'),
            ('total', float('inf'), 'unexpected quote format'),
            ('goods', float('nan'), 'quote has no goods price'),
            ('goods', False, 'quote has no goods price'),
            ('goods', float('inf'), 'quote has no goods price'),
        ):
            q_bad = dict(QUOTE, quote='q-bad-' + bad_field)
            q_bad[bad_field] = bad_val
            g['post'] = lambda c, url, obj, headers, _qb=q_bad: (402, _qb) if 'sku' in obj else (200, {'units': []})
            w_bad = Wallet()
            r_bad = run({'sku': 'egg', 'qty': 2}, w_bad)
            assert not r_bad['ok'] and r_bad.get('error') == exp_err and not w_bad.paid, (bad_field, bad_val, r_bad)
            clean()
    finally:
        g.update(saved)
        clean()
    return 'ok'
