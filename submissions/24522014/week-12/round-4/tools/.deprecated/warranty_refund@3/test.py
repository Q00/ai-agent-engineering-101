def test(run, kit):
    CW = 10 ** 15
    ME = '0x00000000000000000000000000000000000000aa'
    PAYER = '0x00000000000000000000000000000000000000bb'
    class R:
        def __init__(s, j): s._j, s.status_code = j, 200
        def json(s): return s._j
    class H:
        def __init__(s, to=ME, frm=PAYER):
            s.to, s.frm, s.calls = to, frm, []
        def get(s, url, **kw):
            s.calls.append(url)
            if url.endswith('/api/shops'): return R({'shops': [{'name': 'other', 'pubkey': '0xcc'}, {'name': kit.name, 'pubkey': ME.upper().replace('0X', '0x')}]})
            if url.endswith('/api/chain'): return R({'credit_wei': CW})
            raise AssertionError(url)
        def post(s, url, json=None, **kw):
            s.calls.append(url)
            assert json['method'] == 'eth_getTransactionByHash', json
            return R({'result': {'hash': json['params'][0], 'from': s.frm, 'to': s.to}})
    paid = []
    def pay(to, wei, data, role='shop'):
        assert role == 'shop'
        paid.append((to.lower(), wei // CW)); return '0xrefund%d' % len(paid)
    def sale(o, sku='G0667d440', amount=295000, w=72, tx='0xsale'):
        return {'order': o, 'buyer': '손님-' + o, 'sku': sku, 'item': sku, 'amount': amount, 'warranty_hours': w, 'tx_hash': tx}
    def go(broken, sales, rec=None, h=None):
        a = {'test_http': h or H(), 'test_pay': pay, 'test_broken': broken, 'test_sales': sales, 'test_rec': rec or {}, 'test_now': 1796200000}
        return run(a, kit), a.get('test_saved')
    S = {'1': sale('o-m1'), '2': sale('o-food', sku='Grice', amount=5000, w=None), '3': sale('o-m2'), '4': sale('o-m3', amount=400000)}
    # nothing broken: nothing paid, no network
    h = H(); r, _ = go([], S, h=h)
    assert r['status'] == 'nothing_due' and not paid and not h.calls, r
    # a broken food unit, a unit we never sold, one outside the warranty, one above the cap: no refund
    r, _ = go([{'order': 'o-food', 'hours_after_sale': 1}, {'order': 'o-x', 'hours_after_sale': 1}, {'order': 'o-m2', 'hours_after_sale': 80},
               {'order': 'o-m3', 'hours_after_sale': 1}], S)
    assert r['status'] == 'nothing_due' and not paid, r
    assert r['skipped'] == {'o-food': 'no_warranty_item', 'o-x': 'not_our_recorded_sale', 'o-m2': 'outside_warranty', 'o-m3': 'amount 400000'}, r
    # the mattress broke 2.4 h after the sale: refund the sale price to the wallet that paid us, once
    r, s1 = go([{'order': 'o-m1', 'hours_after_sale': 2.4}], S)
    assert r['status'] == 'sent' and paid == [(PAYER, 295000)] and r['tx'] == '0xrefund1' and r['buyer'] == '손님-o-m1', (r, paid)
    assert s1['done']['o-m1']['status'] == 'sent' and s1['done']['o-m1']['tx'] == '0xrefund1', s1
    r, _ = go([{'order': 'o-m1', 'hours_after_sale': 2.4}], S, rec=s1)
    assert r['status'] == 'nothing_due' and len(paid) == 1, (r, paid)
    paid.clear()
    # two due: one per call
    r, s2 = go([{'order': 'o-m1', 'hours_after_sale': 2.4}, {'order': 'o-m2', 'hours_after_sale': 3}], S)
    assert r['status'] == 'sent' and r['order'] == 'o-m1' and r['still_due'] == 1 and len(paid) == 1, r
    r, _ = go([{'order': 'o-m1', 'hours_after_sale': 2.4}, {'order': 'o-m2', 'hours_after_sale': 3}], S, rec=s2)
    assert r['status'] == 'sent' and r['order'] == 'o-m2' and len(paid) == 2, r
    paid.clear()
    # the payment transaction did not go to our wallet: do not pay
    r, _ = go([{'order': 'o-m1', 'hours_after_sale': 2.4}], S, h=H(to='0x00000000000000000000000000000000000000dd'))
    assert r['status'] == 'payer_unverified' and not paid, r
    # a refund that failed after it started stops the tool for good
    def bad(to, wei, data, role='shop'): raise RuntimeError('no receipt')
    a = {'test_http': H(), 'test_pay': bad, 'test_broken': [{'order': 'o-m1', 'hours_after_sale': 2.4}], 'test_sales': S, 'test_rec': {}, 'test_now': 1796200000}
    r = run(a, kit)
    assert r['status'] == 'stopped' and a['test_saved']['stopped']['order'] == 'o-m1' and a['test_saved']['done']['o-m1']['status'] == 'sending', r
    r, _ = go([{'order': 'o-m2', 'hours_after_sale': 1}], S, rec=a['test_saved'])
    assert r['status'] == 'stopped' and not paid, r
    paid.clear()
    # v2: a curtain sold with the warranty is refunded like the mattress; one sold before it (no warranty_hours) is not
    C = {'5': sale('o-c1', sku='G000f6cda', amount=136900), '6': sale('o-c0', sku='G000f6cda', amount=136900, w=None)}
    r, s3 = go([{'order': 'o-c0', 'hours_after_sale': 1}, {'order': 'o-c1', 'hours_after_sale': 1.5}], C)
    assert r['status'] == 'sent' and r['order'] == 'o-c1' and paid == [(PAYER, 136900)] and r['skipped'] == {'o-c0': 'outside_warranty'}, (r, paid)
    assert s3['done']['o-c1']['sku'] == 'G000f6cda' and s3['done']['o-c1']['status'] == 'sent', s3
    # v3: an order change_refund already paid back is not paid again
    paid.clear()
    a = {'test_http': H(), 'test_pay': pay, 'test_broken': [{'order': 'o-m1', 'hours_after_sale': 2.4}], 'test_sales': S, 'test_rec': {}, 'test_now': 1796200000,
         'test_crec': {'done': {'o-m1': {'status': 'sent', 'tx': '0xc1'}}}}
    r = run(a, kit)
    assert r['status'] == 'nothing_due' and r['skipped'] == {'o-m1': 'change_refunded'} and not paid, r
    return 'ok'
