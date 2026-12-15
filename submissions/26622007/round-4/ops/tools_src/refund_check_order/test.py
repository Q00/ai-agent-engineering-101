import json
import os


def test(run, kit):
    for f in ('logs/refund-plans.test.jsonl', 'logs/refunds.test.jsonl', 'logs/sends.test.jsonl'):
        if os.path.exists(f):
            os.remove(f)
    tx = '0x' + 'a' * 64
    settle = {'kind': 'settle', 'seq': 10, 'data': {'order': 't-o1', 'amount': 10000, 'shop_fee': 310, 'tx_hash': tx, 'warranty_hours': 24}}
    broken = {'kind': 'broken', 'seq': 20, 'data': {'order': 't-o1', 'hours_after_sale': 5.0, 'warranty_hours': 24, 'refunded': 0}}
    late = {'kind': 'broken', 'seq': 20, 'data': {'order': 't-o1', 'hours_after_sale': 30.0, 'warranty_hours': 24}}
    try:
        assert not run({}, kit)['ok']
        assert '고장' in run({'order': 't-o1', '_sealed': [settle]}, kit)['error']
        assert '보증' in run({'order': 't-o1', '_sealed': [settle, late]}, kit)['error']
        assert '403' in run({'order': 't-o1', '_sealed_status': 403}, kit)['error']
        r = run({'order': 't-o1', '_sealed': [settle, broken]}, kit)
        assert r['ok'] and r['plan']['amount'] == 9690 and r['plan']['gross'] == 10000, r   # net = 10000 - 310
        miss = {'event': 'unsettled', 'order': 't-o2', 'tx_hash': '0x' + 'b' * 64, 'digest_hex': 'ab' * 32, 'price': 5000}
        issue = dict(miss, event='issued', tx_hash=None)
        assert run({'order': 't-o2', '_checkouts': [miss]}, kit)['operator_review']
        assert run({'order': 't-o2', '_checkouts': [issue, miss, dict(miss, event='settle_sent')]}, kit)['operator_review']
        r = run({'order': 't-o2', '_checkouts': [issue, miss]}, kit)
        assert r['ok'] and r['plan']['kind'] == 'unsettled' and r['plan']['amount'] is None, r
        assert not run({'order': 't-o2', '_checkouts': [issue, miss], '_sales': [{'order': 'x', 'tx_hash': miss['tx_hash']}]}, kit)['ok']
        assert '없습니다' in run({'order': 't-o3'}, kit)['error']
        nofee = dict(settle, data={k: v for k, v in settle['data'].items() if k != 'shop_fee'})
        assert run({'order': 't-o1', '_sealed': [nofee, broken]}, kit)['plan']['amount'] == 9690   # 10000//100 + 210
        twice = [issue, miss, dict(miss, order='t-o9')]
        assert '다른 주문' in run({'order': 't-o2', '_checkouts': twice}, kit)['error']
        # the unsettled path keeps its plan, also when the ledger has an owed line for the same payment
        r = run({'order': 't-o2', '_checkouts': [issue, miss], '_payments': [{'kind': 'paid_unsettled', 'id': 'owed-' + miss['tx_hash'],
                 'tx_hash': miss['tx_hash'], 'amount': 4740.0, 'payer': '0x' + '1' * 40, 'checkout_order': 't-o2'}]}, kit)
        assert r['ok'] and r['plan']['kind'] == 'unsettled' and set(r['plan']) == {
            'kind', 'source', 'tx_hash', 'digest_hex', 'gross', 'shop_fee', 'amount', 'stage', 'order', 'ts', 'basis', 'plan_id'}, r
        # A warranty sale and a distinct declined transfer share the checkout order.
        dup = dict(miss, order='t-o1', post=True)
        ck = dict(dup, event='issued', tx_hash=None)
        mixed = {'order': 't-o1', '_sealed': [settle, broken], '_checkouts': [ck, dup],
                 '_sales': [{'order': 't-o1', 'tx_hash': tx}]}
        for args in (
            mixed,
            dict(mixed, tx_hash='0x' + 'f' * 64),
            dict(mixed, tx_hash=dup['tx_hash'], _checkouts=[dict(ck, digest_hex='ff' * 32), dup]),
            dict(mixed, tx_hash=dup['tx_hash'], _checkouts=[ck, dup, dict(ck, order='reused')]),
            dict(mixed, tx_hash=dup['tx_hash'], _sales=mixed['_sales'] + [{'order': 'other', 'tx_hash': dup['tx_hash']}]),
            dict(mixed, tx_hash=dup['tx_hash'], _checkouts=[ck, dup, dict(dup, event='settle_sent')]),
            {'order': 't-o1', '_checkouts': [ck, dup, dict(dup, tx_hash='0x' + 'c' * 64)]},
            dict(mixed, _checkouts=[ck, dict(dup, event='paid_seen')]),
        ):
            decision = run(args, kit)
            assert not decision['ok'] and decision.get('operator_review') is True, decision
        with open('logs/refund-plans.test.jsonl') as f:
            latest = [json.loads(line) for line in f][-1]
        assert latest['stage'] == 1 and latest.get('attempt_id') and not latest.get('tx_hash')
        r = run(dict(mixed, _sealed=[settle], tx_hash=dup['tx_hash'].upper()), kit)
        assert r['ok'] and r['plan']['kind'] == 'unsettled', r
        assert r['plan']['tx_hash'] == dup['tx_hash'] and r['plan']['digest_hex'] == ck['digest_hex'], r
        r = run(dict(mixed, tx_hash=tx), kit)
        assert r['ok'] and r['plan']['kind'] == 'settled' and r['plan']['tx_hash'] == tx, r
        # balance-diff-rca-1127: paid with no settle and no unsettled record, only the ledger's owed-<tx> line
        otx, payer = '0x' + 'c' * 64, '0x' + '1' * 40
        issued = {'event': 'issued', 'order': 'ck-1', 'price': 13470, 'digest_hex': 'cd' * 32, 'unit': 'u-1'}
        owed = {'kind': 'paid_unsettled', 'id': 'owed-' + otx, 'tx_hash': otx, 'amount': 13126.0, 'payer': payer,
                'checkout_order': 'ck-1', 'order': 'o-m1', 'held_order': None}
        base = {'_checkouts': [issued], '_payments': [owed]}
        r = run(dict(base, order='ck-1'), kit)
        assert r['ok'] and r['plan']['kind'] == 'owed' and r['plan']['amount'] == 13126 and r['plan']['payer'] == payer \
            and r['plan']['tx_hash'] == otx and r['plan']['digest_hex'] == 'cd' * 32 and r['plan']['gross'] == 13470 \
            and r['plan']['shop_fee'] == 344, r
        assert r['plan']['candidate_orders'] == ['o-m1'] and 'market_order' not in r['plan'], r
        assert not run(dict(base, order='o-m1'), kit)['ok']
        assert run(dict(base, order='ck-1', _checkouts=[issued, dict(issued, event='settle_sent', tx_hash=otx)]),
                   kit)['operator_review']
        # Guessed order cannot retire a prior checkout plan, even when its
        # paid_unsettled row names the same transfer. A recovered sale can.
        g = run.__globals__
        original = g['sealed_rows']
        fresh = dict(issued, order='ck-new', digest_hex=issue['digest_hex'], price=5000)
        ledger = {'_checkouts': [fresh, dict(miss, order='ck-new')]}
        alias = dict(owed, checkout_order='ck-new', order='o-new-market', tx_hash=miss['tx_hash'],
                     id='owed-' + miss['tx_hash'])
        sale = dict(order='o-new-market', checkout_order='ck-new', tx_hash=miss['tx_hash'], sealed=True)
        place = 'logs/refund-plans.test.jsonl'

        def latest():
            with open(place) as f:
                return json.loads(list(f)[-1])

        old = run(dict(ledger, order='ck-new', _payments=[alias]), kit)
        assert old['ok'] and old['plan']['candidate_orders'] == ['o-new-market'], old
        assert run({'order': 'o-new-market', 'tx_hash': tx, '_payments': [alias]}, kit)['operator_review']
        assert 'ck-new' not in g['_plan_keys'](latest())
        assert run({'order': 'o-new-market', 'tx_hash': tx, '_sales': [sale]}, kit)['operator_review']
        assert 'ck-new' in g['_plan_keys'](latest())
        other_sale = dict(sale, order='o-late-market', checkout_order='ck-late')
        early = run({'order': 'ck-late', '_checkouts': [dict(fresh, order='ck-late'), dict(miss, order='ck-late')]}, kit)
        assert early['ok'], early

        def sealed(kit_, args_, order):
            args_['_sales'].append(other_sale)  # committed while the market read was outstanding
            return original(kit_, args_, order)

        g['sealed_rows'] = sealed
        try:
            assert run({'order': 'o-late-market', 'tx_hash': tx, '_sales': []}, kit)['operator_review']
        finally:
            g['sealed_rows'] = original
        assert latest().get('attempt_id') and 'ck-late' in g['_plan_keys'](latest())
        assert '없습니다' in run({'order': 'ck-1', '_checkouts': [issued]}, kit)['error']             # no owed line
        assert '없습니다' in run({'order': 'ck-2', '_checkouts': [issued], '_payments': [owed]}, kit)['error']
        rl = {'kind': 'refund', 'id': 'refund-0x' + 'e' * 64, 'tx_hash': '0x' + 'e' * 64, 'order': 'o-m1', 'said_order': 'ck-1'}
        for line in (rl, dict(rl, said_order=None), dict(rl, order='ck-1', said_order=None)):
            assert '이미' in run(dict(base, order='ck-1', _payments=[owed, line]), kit)['error']   # the ledger paired a refund
        sold = {'kind': 'sale', 'id': 'sale-o-m1', 'tx_hash': otx, 'note': 'reclassifies owed-' + otx + ': settled later'}
        assert '판매' in run(dict(base, order='ck-1', _payments=[owed, sold]), kit)['error']
        assert '판매' in run(dict(base, order='ck-1', _sales=[{'order': 'o-x', 'tx_hash': otx}]), kit)['error']
        assert run(dict(base, order='ck-1', _sales=[{'order': 'o-m1', 'tx_hash': '0x' + 'f' * 64}]), kit)['ok']
        assert run(dict(base, order='ck-1', _checkouts=[issued, {'event': 'settled', 'order': 'ck-1'}]), kit)['operator_review']
        assert '금액' in run(dict(base, order='ck-1', _payments=[dict(owed, amount=13000.0)]), kit)['error']
        assert '금액' in run(dict(base, order='ck-1', _checkouts=[dict(issued, price=13000)]), kit)['error']
        assert '주소' in run(dict(base, order='ck-1', _payments=[dict(owed, payer='0x12')]), kit)['error']
        assert not run(dict(base, order='ck-1', _payments=[dict(owed, held_order='o-h')]), kit)['ok']   # maybe a sale's
        assert '결제서' in run({'order': 'ck-1', '_payments': [owed]}, kit)['error']                    # no checkout of ours
        assert not run(dict(base, order='ck-1', _payments=[owed, dict(owed, id='owed-0x' + 'd' * 64, tx_hash='0x' + 'd' * 64)]), kit)['ok']
        assert not run(dict(base, order='ck-1', _checkouts=[issued, dict(issued, order='ck-9')]), kit)['ok']   # one digest, two orders
        # review r1 I1: a refund the ledger wrote with no single order, or as a transfer_out, to this payer after the payment
        owed_t = dict(owed, ts=1000, counterparty='김상용-d1c2')
        for line in ({'kind': 'refund', 'order': None, 'orders_of_payer': ['o-m1', 'o-z'], 'counterparty': 'x', 'ts': 900},
                     {'kind': 'refund', 'order': None, 'counterparty': '김상용-d1c2', 'ts': 2000},
                     {'kind': 'transfer_out', 'id': 'out-0x1', 'counterparty': payer, 'ts': 2000}):
            assert '환불' in run(dict(base, order='ck-1', _payments=[owed_t, line]), kit)['error'], line
        before = {'kind': 'transfer_out', 'id': 'out-0x1', 'counterparty': '김상용-d1c2', 'ts': 900}
        assert run(dict(base, order='ck-1', _payments=[owed_t, before]), kit)['ok']        # sent before it paid us
        # review r1 M2: an unsettled record for the same payment goes the unsettled way (by our checkout id)
        assert run(dict(base, order='ck-1', _checkouts=[issued, {'event': 'unsettled', 'order': 'ck-1', 'tx_hash': otx,
                                  'digest_hex': 'cd' * 32}]), kit)['plan']['kind'] == 'unsettled'
        # review r1 M3: a non-finite amount is a refusal, not a crash
        assert '금액' in run(dict(base, order='ck-1', _payments=[dict(owed, amount=float('nan'))]), kit)['error']
        assert '금액' in run(dict(base, order='ck-1', _payments=[dict(owed, amount=float('inf'))]), kit)['error']
        for bad in (float('nan'), float('inf')):                                                 # review r2 m1
            assert '금액' in run(dict(base, order='ck-1', _checkouts=[dict(issued, price=bad)]), kit)['error']
        assert '없습니다' in run(dict(base, order='None', _payments=[dict(owed, order=None)]), kit)['error']   # review r2 m3
        # review r1 M1: refunds.jsonl paid_tx compared without case
        with open('logs/refunds.test.jsonl', 'w') as f:
            f.write('{"purpose":"refund","order":"other","paid_tx":"%s"}\n' % otx.upper().replace('0X', '0x'))
        assert '이미' in run(dict(base, order='ck-1'), kit)['error']
        with open('logs/refunds.test.jsonl', 'w') as f:
            f.write('{"purpose":"refund","order":"other","paid_tx":"%s"}\n' % otx)
        assert '이미' in run(dict(base, order='ck-1'), kit)['error']                                   # refunds.jsonl, same payment
        os.remove('logs/refunds.test.jsonl')
        with open('logs/refunds.test.jsonl', 'w') as f:
            f.write('{"purpose":"refund","order":"t-o9","paid_tx":"%s","tx_hash":"0x1"}\n' % miss['tx_hash'])
        assert '이미' in run({'order': 't-o2', '_checkouts': [issue, miss]}, kit)['error']                # same payment, other id
        with open('logs/refunds.test.jsonl', 'w') as f:
            f.write('{"purpose":"refund","order":"t-o1","tx_hash":"0x1"}\n')
        assert '이미' in run({'order': 't-o1', '_sealed': [settle, broken]}, kit)['error']
        # An old owed plan's market guess is not an ID of the same order.
        journal = 'logs/refund-plans.test.jsonl'
        with open(journal, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'stage': 1, 'order': 'old-ck', 'kind': 'owed',
                                'market_order': 'unrelated', 'ts': 1}) + '\n')
        assert not run({'order': 'old-ck'}, kit)['ok']
        with open(journal, encoding='utf-8') as f:
            last = json.loads(list(f)[-1])
        assert 'unrelated' not in last.get('alias_orders', []), last
        # Neon Part C I1: strict _lines() raises on torn/non-dict journal files (fail closed) & torn refunds.test.jsonl
        g_rco = run.__globals__
        try:
            with open('logs/refunds.test.jsonl', 'w', encoding='utf-8') as f:
                f.write('{broken json\n')
            r_torn_rf = run({'order': 'o-torn-rf'}, kit)
            assert not r_torn_rf['ok'] and r_torn_rf.get('operator_review') is True, r_torn_rf
        finally:
            if os.path.exists('logs/refunds.test.jsonl'):
                os.remove('logs/refunds.test.jsonl')
        try:
            with open('logs/refund-plans.test.jsonl', 'a', encoding='utf-8') as f:
                f.write('123\n')
            r_nondict = run({'order': 'o-nondict'}, kit)
            assert not r_nondict['ok'] and '기록하지 못했습니다' in r_nondict.get('error', ''), r_nondict
        finally:
            if os.path.exists('logs/refund-plans.test.jsonl'):
                os.remove('logs/refund-plans.test.jsonl')
        # Strict _lines helper itself fails closed on torn/non-dict lines
        with open('logs/refunds.test.jsonl', 'w', encoding='utf-8') as f:
            f.write('[1, 2, 3]\n')
        try:
            try:
                g_rco['_lines']('logs/refunds.test.jsonl')
                raise AssertionError('non-dict line must raise')
            except ValueError:
                pass
        finally:
            if os.path.exists('logs/refunds.test.jsonl'):
                os.remove('logs/refunds.test.jsonl')
        # Neon Part C I2: checkout_order in sales.jsonl participates in multi-tx disambiguation, owed conflict, and aliased already()
        tx_a, tx_b, dg_c2 = '0x' + 'a1' * 32, '0x' + 'b2' * 32, 'c2' * 32
        ck_c2 = [
            {'event': 'issued', 'order': 'ck-c2', 'digest_hex': dg_c2, 'price': 10000},
            {'event': 'unsettled', 'order': 'ck-c2', 'digest_hex': dg_c2, 'tx_hash': tx_b, 'post': True},
        ]
        sale_c2 = [{'order': 'o-mkt-c2', 'checkout_order': 'ck-c2', 'tx_hash': tx_a, 'sealed': True}]
        # Without explicit tx_hash, ck-c2 sees both tx_a (from sales.checkout_order) and tx_b (from checkouts) -> operator_review!
        r_amb_c2 = run({'order': 'ck-c2', '_checkouts': ck_c2, '_sales': sale_c2}, kit)
        assert not r_amb_c2['ok'] and r_amb_c2.get('operator_review') is True, r_amb_c2
        # owed_plan refuses when recovered sealed sale names checkout_order='ck-c2'
        owed_c2 = [{'kind': 'paid_unsettled', 'id': 'owed-' + tx_b, 'tx_hash': tx_b, 'amount': 9690,
                    'payer': '0x' + '1' * 40, 'checkout_order': 'ck-c2', 'ts': 100}]
        r_owed_c2 = run({'order': 'ck-c2', '_checkouts': [ck_c2[0]], '_sales': sale_c2, '_payments': owed_c2, 'tx_hash': tx_b}, kit)
        assert not r_owed_c2['ok'], r_owed_c2
        # aliased already() blocks refund on ck-c2 when prior refund recorded under o-mkt-c2
        try:
            with open('logs/refunds.test.jsonl', 'w', encoding='utf-8') as f:
                f.write(json.dumps({'order': 'o-mkt-c2', 'purpose': 'refund'}) + '\n')
            r_alias_alr = run({'order': 'ck-c2', 'tx_hash': tx_b, '_checkouts': ck_c2, '_sales': sale_c2}, kit)
            assert not r_alias_alr['ok'] and '이미 환불' in r_alias_alr.get('error', ''), r_alias_alr
        finally:
            if os.path.exists('logs/refunds.test.jsonl'):
                os.remove('logs/refunds.test.jsonl')
        # Neon Part C I3: sale_correction reclassification & same-order distinct-tx settled checkout row refused at stage 1
        r_corr = run({'order': 'ck-c3', '_checkouts': [
            {'event': 'issued', 'order': 'ck-c3', 'digest_hex': dg_c2, 'price': 10000},
            {'event': 'unsettled', 'order': 'ck-c3', 'digest_hex': dg_c2, 'tx_hash': tx_b, 'post': True},
        ], '_payments': [{'kind': 'sale_correction', 'corrected_tx': tx_b}]}, kit)
        assert not r_corr['ok'] and r_corr.get('operator_review') is True, r_corr
        r_set_other = run({'order': 'ck-c3b', 'tx_hash': tx_b, '_checkouts': [
            {'event': 'issued', 'order': 'ck-c3b', 'digest_hex': dg_c2, 'price': 10000},
            {'event': 'settled', 'order': 'ck-c3b', 'digest_hex': dg_c2, 'tx_hash': tx_a, 'settlement_bound': True},
            {'event': 'unsettled', 'order': 'ck-c3b', 'digest_hex': dg_c2, 'tx_hash': tx_b, 'post': True},
        ]}, kit)
        assert not r_set_other['ok'] and r_set_other.get('operator_review') is True, r_set_other
        # Neon Part C M2: explicit tx_hash=None treated as omitted for single-tx order
        r_null_tx = run({'order': 'ck-c4', 'tx_hash': None, '_checkouts': [
            {'event': 'issued', 'order': 'ck-c4', 'digest_hex': dg_c2, 'price': 10000},
            {'event': 'unsettled', 'order': 'ck-c4', 'digest_hex': dg_c2, 'tx_hash': tx_b, 'post': True},
        ]}, kit)
        assert r_null_tx['ok'] is True and r_null_tx['plan']['tx_hash'] == tx_b, r_null_tx
        # survey-fix-1208 P3 (12/05 17:55 남정욱-3bad 돼지갈비 9,300): the customer's checkout order 447d6518 is found
        # through the market order o-95cc382d9156 its sealed sale line names; before that line exists it is pending.
        import time as _t
        ck_p, mk_p = '447d6518-f7f8-4ac0-9ace-cd1a70f755d3', 'o-95cc382d9156'
        tx_p, dg_p = '0x2bd9bdc26bb9d8285ad5d6eb72539c4de507a6f96b4d767a48d22cbbd0894dfb', \
            '4e9869f21b9ae2a8b0715f302c5d021cca2a9d41d461b1766193b83bab6c8515'
        iss_p = {'event': 'issued', 'ts': 1796460865, 'order': ck_p, 'unit': 'u-e11dc39c2bea', 'sku': 'G0395550e',
                 'price': 9300, 'grade': 'B', 'warranty_hours': 24, 'digest_hex': dg_p, 'holder': ck_p, 'buyer': '남정욱-3bad'}
        seen_p = {'event': 'paid_seen', 'ts': 1796460894, 'order': ck_p, 'unit': 'u-e11dc39c2bea', 'digest_hex': dg_p,
                  'tx_hash': tx_p}
        sale_p = {'ts': 1796460880, 'order': mk_p, 'checkout_order': ck_p, 'sku': 'G0395550e', 'unit': 'u-e11dc39c2bea',
                  'grade': 'B', 'warranty_hours': 24, 'amount': 9300, 'shop_fee': 303, 'tx_hash': tx_p,
                  'payer': '0x5679b9e682ea3ba62cd4749c540dd26775517bbc', 'sealed': True, 'ledger': 88332,
                  'checkout_digest_hex': dg_p}
        st_p = {'kind': 'settle', 'seq': 88332, 'data': {'order': mk_p, 'amount': 9300, 'shop_fee': 303, 'tx_hash': tx_p,
                                                         'warranty_hours': 24}}
        br_p = {'kind': 'broken', 'seq': 88400, 'data': {'order': mk_p, 'hours_after_sale': 3.0, 'warranty_hours': 24}}
        by_p = {mk_p: [st_p, br_p]}
        for asked in (ck_p, mk_p):                    # by our checkout order (alias) and by the market order
            r_al = run({'order': asked, '_sealed_by': by_p, '_sales': [sale_p], '_checkouts': [iss_p, seen_p]}, kit)
            assert r_al['ok'] and r_al['plan']['kind'] == 'settled' and r_al['plan']['amount'] == 8997 \
                and r_al['plan']['tx_hash'] == tx_p, (asked, r_al)
            r_nb = run({'order': asked, '_sealed_by': {mk_p: [st_p]}, '_sales': [sale_p], '_checkouts': [iss_p, seen_p]}, kit)
            assert not r_nb['ok'] and '고장' in r_nb['error'] and '없습니다' in r_nb['error'] \
                and '정산 기록도' not in r_nb['error'], (asked, r_nb)   # found; only no broken row
        # before payment_ledger writes the sale line (17:54:58, paid 17:54:54): pending, not 'no record'
        now_p = int(_t.time())
        fresh_p = dict(seen_p, ts=now_p - 4)
        r_pd = run({'order': ck_p, '_sealed_by': {}, '_sales': [], '_checkouts': [dict(iss_p, ts=now_p - 33), fresh_p]}, kit)
        assert not r_pd['ok'] and r_pd.get('code') == 'sale_record_pending' and r_pd.get('pending') is True \
            and r_pd['tx_hash'] == tx_p and 0 < r_pd['retry_after_s'] <= 900 and '15분' in r_pd['error'], r_pd
        # an old payment with no line stays the plain refusal; an owed line still goes the owed way
        r_old = run({'order': ck_p, '_sales': [], '_checkouts': [iss_p, seen_p]}, kit)
        assert not r_old['ok'] and r_old.get('code') is None and '없습니다' in r_old['error'], r_old
        r_un = run({'order': ck_p, '_sales': [], '_checkouts': [iss_p]}, kit)          # never paid
        assert not r_un['ok'] and r_un.get('code') is None, r_un
        return 'ok'
    finally:
        for f in ('logs/refund-plans.test.jsonl', 'logs/refunds.test.jsonl', 'logs/sends.test.jsonl'):
            if os.path.exists(f):
                os.remove(f)
