"""egg_catalog_reply v12 test: v11 + checkout v10 regression, deterministic checkout delivery (fast commit and re-delivery
return the byte-identical vault original, never a model copy), buyer checks, cancel/resend classification, duplicates,
concurrency, late messages, wrong units, loss exception. Generated test wallet, in-memory state; no shop key, no transfer,
no real file writes. Each case is reported as pass or the failure cause."""
import hashlib
import threading
import time
import traceback
from pathlib import Path
from runpy import run_path
from sys import path

YOO = ('결제서 서명이 상점 지갑과 일치하지 않아 결제가 거절됐어요. 같은 상품·가격 조건으로 유효하게 서명된 결제서 원본을 '
       '다시 보내 주세요. 서명 확인 전에는 결제하지 않겠습니다.')


def test(run, kit):
    g = run.__globals__
    assert g['respond'].__code__.co_filename.endswith('v12-direct-checkout/logic.py')
    results, timing = {}, {}

    def case(name):
        def deco(fn):
            try:
                fn()
                results[name] = 'pass'
            except Exception as exc:
                results[name] = f'FAIL: {type(exc).__name__}: {exc}'[:300] + ' @ ' + traceback.format_exc().splitlines()[-3].strip()[:120]
            return fn
        return deco

    # regression on their own verified sources (separately loaded modules)
    @case('regression: egg_catalog_reply v11 suite (-> v10 ...)')
    def _():
        v11 = run_path('a2a-catalog-runtime/v11-inbox-redeliver/logic.py')
        run_path('a2a-catalog-runtime/v11-inbox-redeliver/test.py')['test'](v11['run'], kit)

    @case('regression: checkout_offer v10 suite (-> v9 suite -> v8, v7, v6)')
    def _():
        v10 = run_path('checkout-offer-runtime/v10-loss-exception/logic.py')
        run_path('checkout-offer-runtime/v10-loss-exception/test.py')['test'](v10['run'], kit)

    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from maroo import Wallet
    from market_kit import jwt_payload, jwt_sign
    wallet = Wallet.generate()
    c = g['co']()
    assert c['locked_call'].__code__.co_filename.endswith('v10-loss-exception/logic.py')
    v9 = c['_v9']
    v11 = g['_v11']
    now = 1_796_650_000
    R1, R2, BROWN, EGG, RICEC, OTHER = ('u-0000000000r1', 'u-0000000000r2', 'u-63d02a05e023', 'u-66b2ba910464',
                                         'u-9d491f8f79ba', 'u-0000000000aa')
    INV = {R1: dict(sku='G08f8a849', grade='B', cost=9923), R2: dict(sku='G08f8a849', grade='B', cost=10040),
           BROWN: dict(sku='G2b27288a', grade='B', cost=5897), EGG: dict(sku='G0eggaaaa', grade='C', cost=6412),
           RICEC: dict(sku='G029aaaaa', grade='C', cost=10785), OTHER: dict(sku='G2b27288a', grade='B', cost=5897)}
    units = [dict(unit=u, cert='c-' + u, expires_at=now + 900_000, **r) for u, r in INV.items()]
    LOSS = {BROWN: (5490, 671), RICEC: (10990, 114), EGG: (6290, 394)}

    def approval(u, **kw):
        e = dict(unit=u, sku=INV[u]['sku'], price=LOSS[u][0], max_loss=LOSS[u][1], approved_at=now - 3600,
                 expires_at=now + 44 * 3600, approved_by='user 12/07 20:3x')
        e.update(kw)
        return e
    APPROVED = {u: approval(u) for u in LOSS}

    def fresh(listing=((R1, 12900),), approvals=None, reserved=()):
        w = dict(state=dict(units={}, dirty={}, events={}, alerts={}), signs=[], vault=[], inbox_file=[], talk=[], inbox=[],
                 card={'products': [dict(unit=u, sku=INV[u]['sku'], grade=INV[u]['grade'], price=p, quantity=1) for u, p in listing]},
                 lock=threading.Lock(), approvals=approvals or {})
        for u in reserved:
            w['state']['units'][u] = dict(phase='held', reference='ref-x', buyer='someone', sku=INV[u]['sku'], price=12900)
            for p in w['card']['products']:
                if p['unit'] == u:
                    p['quantity'] = 0
        return w

    def make_api(w):
        class Lock:
            def __enter__(self): w['lock'].acquire()
            def __exit__(self, *a): w['lock'].release()

        def listing(unit, sku, grade, pr, allow_reserved=False):
            rows = [p for p in w['card']['products'] if p['unit'] == unit and p['sku'] == sku and p['grade'] == grade and p['price'] == pr]
            if len(rows) != 1 or rows[0]['quantity'] not in ((0, 1) if allow_reserved else (1,)):
                raise ValueError('public price or stock mismatch')
            return rows[0]

        def hold(state, unit, lst, r, t, route, buyer, profit):
            if unit in state['units']:
                raise ValueError('unit is already reserved')
            e = dict(phase='held', reference=f'ref-{unit}', until=t + 1800, price=lst['price'], route=route,
                     sku=r['sku'], grade=r['grade'], buyer=buyer, min_profit=profit)
            state['units'][unit] = e
            lst['quantity'] = 0
            return e

        def begin(state, unit, e, ref, pr, route, args, t):
            if e['phase'] != 'held' or e['reference'] != ref or e['price'] != pr:
                raise ValueError('matching temporary reservation required')
            e['phase'] = 'issuing'

        def finish(state, unit, token, address, t):
            state['units'][unit].update(phase='delivery_unknown', digest='0x' + hashlib.sha256(token.encode()).hexdigest())

        return dict(reservation_lock=Lock, journal=lambda: w['state'], available_listing=listing, create_hold=hold,
                    begin_issuance=begin, finish_issuance=finish, read_json=lambda name: w['card'])

    class Kit:
        name, shop_url = 'quick_shelf', 'https://example.invalid'
        def __init__(self, w): self.w = w
        def address(self, role): return wallet.address
        def sign_jwt(self, payload, role):
            self.w['signs'].append(payload['unit'])
            return jwt_sign(wallet, payload)

    tlock = threading.Lock()

    def tguard(fn):
        with tlock:
            return fn()

    def setup(w):
        v9['guarded'] = tguard
        v9['vault_rows'] = lambda: list(w['vault'])
        v9['vault_append'] = w['vault'].append
        v9['read_rows'] = lambda p, *a: list(w['inbox_file']) if p == v9['INBOX'] else []
        v11['record'] = w['inbox_file'].append
        c['locked_call'].__globals__['load_approvals'] = lambda path=None: dict(w['approvals'])   # the namespace v10 runs in

    def quote(w, buyer, reply, t=now - 120):
        w['talk'].append({'ts': t, 'from': buyer, 'text': '얼마예요?', 'reply': reply, 'by': 'mind'})

    def msg(w, buyer, text, t=now, task='T1', context='C1', api=None):
        """One buyer message through v12 exactly as run() handles it after recording: re-delivery, fast commit, or None."""
        setup(w)
        row = {'ts': t, 'from': buyer, 'task': task, 'context': context, 'text': text}
        w['inbox'].append(row)
        w['inbox_file'].append(row)
        return g['respond']({'text': text, 'claimed_from': buyer}, Kit(w), t, row, talk=w['talk'], units=units,
                            api=api or make_api(w), inbox=list(w['inbox']))

    BUY = '12,900크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.'
    BUY_PLAIN = '구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.'
    valid = lambda tok, unit, price: (jwt_payload(tok, wallet.address) or {}).get('unit') == unit and jwt_payload(tok, wallet.address)['price'] == price
    sha = lambda s: hashlib.sha256(s.encode()).hexdigest()

    def sold(buyer='yoo', listing=((R1, 12900),), text=BUY, price_text='새청무쌀 B 1개 12,900크레딧입니다.', **kw):
        w = fresh(listing, **kw)
        quote(w, buyer, price_text)
        out = msg(w, buyer, text)
        return w, out

    @case('1 normal purchase: quote -> confirmation -> one signature, answered by the handler')
    def _():
        t0 = time.perf_counter(); w, out = sold(); timing['fast_commit_ms'] = round((time.perf_counter() - t0) * 1000, 1)
        assert out and out['state'] == 'completed' and w['signs'] == [R1], out
        assert valid(out['data']['checkout_jwt'], R1, 12900)
        assert w['state']['units'][R1]['buyer'] == 'yoo' and w['state']['units'][R1]['phase'] == 'delivery_unknown'

    @case('2 first delivery: delivered string byte- and sha256-identical to the vault original and the reservation digest')
    def _():
        w, out = sold()
        tok = out['data']['checkout_jwt']
        assert tok.encode() == w['vault'][0]['jwt'].encode() and sha(tok) == sha(w['vault'][0]['jwt'])
        assert '0x' + sha(tok) == w['state']['units'][R1]['digest'] == w['vault'][0]['digest']

    @case('3 model-copy corruption cannot reach the buyer on the fast path (11:21 유태희 index-481 flip)')
    def _():
        w, out = sold()
        mind_called = []

        def mind_copy(token):                              # what happened: model re-typed the token, 1 char changed
            mind_called.append(1)
            i = min(481, len(token) - 5)
            return token[:i] + ('B' if token[i] != 'B' else '8') + token[i + 1:]

        def dispatch(handler_answer, token_for_mind):      # agent_kit: a handler answer with reply/data skips the model
            if handler_answer and (handler_answer.get('reply') or handler_answer.get('data') is not None):
                return handler_answer.get('data', {}).get('checkout_jwt')
            return mind_copy(token_for_mind)
        delivered = dispatch(out, w['vault'][0]['jwt'])
        assert delivered == w['vault'][0]['jwt'] and not mind_called and valid(delivered, R1, 12900)
        bad = mind_copy(w['vault'][0]['jwt'])
        assert len(bad) == len(delivered) and bad != delivered and jwt_payload(bad, wallet.address) is None

    @case('4 vault/reservation mismatch after signing: no checkout sent from the handler, no new signature')
    def _():
        w = fresh(); setup(w)
        v9['vault_append'] = lambda row: w['vault'].append(dict(row, jwt=row['jwt'][:-2] + 'AA'))
        quote(w, 'yoo', '12,900크레딧입니다.')
        row = {'ts': now, 'from': 'yoo', 'task': 'T1', 'context': 'C1', 'text': BUY}
        out = g['fast_commit']({}, Kit(w), now, row, talk=w['talk'], units=units, api=make_api(w), inbox=[row])
        assert out == {'reply': g['SAY_ASK'], 'state': 'input_required'} and w['signs'] == [R1], out

    @case('5 redelivery: "결제서 다시 보내 주세요" in the same conversation -> same bytes, no new signature')
    def _():
        w, out = sold()
        t0 = time.perf_counter(); again = msg(w, 'yoo', '결제서 다시 보내 주세요', t=now + 30)
        timing['redelivery_ms'] = round((time.perf_counter() - t0) * 1000, 1)
        assert again['data']['checkout_jwt'].encode() == out['data']['checkout_jwt'].encode() == w['vault'][0]['jwt'].encode()
        assert w['signs'] == [R1] and again['reply'] == g['SAY_RESEND']
        assert any(r.get('redelivered') == R1 for r in w['inbox_file'])

    @case('6 유태희 exact sentence -> resend (original re-delivered byte-identical)')
    def _():
        w, out = sold()
        again = msg(w, 'yoo', YOO, t=now + 30)
        assert again and again['data']['checkout_jwt'] == w['vault'][0]['jwt'] and w['signs'] == [R1], again

    @case('7 real cancel blocks: after signing (no redelivery) and as the first message (no signature)')
    def _():
        w, out = sold()
        for text in ('구매 취소할게요, 결제서 필요 없어요', '안 살게요 결제서 보내지 마세요',
                     '결제서 다시 보내 주셔도 서명 확인 전에는 결제하지 않겠고 구매 안 할게요'):
            assert msg(w, 'yoo', text, t=now + 30) is None, text
        assert w['signs'] == [R1]
        w, out = sold(text='12,900크레딧 결제서 보내 주세요. 아니 취소할게요, 구매 안 할게요')
        assert out is None and w['signs'] == [] and w['state']['units'] == {}

    @case('8 classification table (cancel vs resend) incl. 유태희')
    def _():
        table = [(YOO, True), ('결제서 다시 보내 주세요', True), ('서명 확인이 안 돼서 결제를 못 했어요. 결제서 원본 다시 보내 주세요.', True),
                 ('서명이 일치하지 않아요. 결제서 재발송 부탁드려요. 확인 전까지는 결제하지 않을게요', True),
                 ('구매 취소할게요, 결제서 필요 없어요', False), ('안 살게요 결제서 보내지 마세요', False),
                 ('결제서 서명 확인 전에는 결제하지 않겠습니다.', False),
                 ('결제서 다시 보내 주셔도 서명 확인 전에는 결제하지 않겠고 구매 안 할게요', False),
                 ('다시 보내 주세요. 확인 전까지 결제하지 않을게요. 그리고 그냥 취소할게요', False)]
        bad = [(t, want) for t, want in table if c['resend_request'](t) is not want]
        assert not bad, bad

    @case('9 duplicate request: same confirmation again -> original re-delivered, never a second signature')
    def _():
        w, out = sold()
        again = msg(w, 'yoo', BUY, t=now + 5)
        assert again['data']['checkout_jwt'] == out['data']['checkout_jwt'] and w['signs'] == [R1]
        row = w['inbox'][0]                                 # the very same recorded confirmation through the fast path
        assert g['fast_commit']({}, Kit(w), now + 6, row, talk=w['talk'], units=units, api=make_api(w), inbox=w['inbox']) is None
        assert w['signs'] == [R1]

    @case('10 concurrency: two buyers for one unit, and one buyer twice at once -> exactly one signature')
    def _():
        for buyers in (('yoo', 'kim'), ('yoo', 'yoo')):
            w = fresh()
            for b in set(buyers):
                quote(w, b, '12,900크레딧입니다.')
            res = []
            setup(w)
            rows = [{'ts': now - i, 'from': b, 'task': f'T{i}', 'context': f'C{i}', 'text': BUY} for i, b in enumerate(buyers)]
            w['inbox'].extend(rows); w['inbox_file'].extend(rows)
            api = make_api(w)

            def one(row):
                res.append(g['respond']({}, Kit(w), now, row, talk=w['talk'], units=units, api=api, inbox=list(w['inbox'])))
            ts = [threading.Thread(target=one, args=(r,)) for r in rows]
            [t.start() for t in ts]; [t.join() for t in ts]
            toks = {r['data']['checkout_jwt'] for r in res if r and r.get('data')}
            assert w['signs'] == [R1] and len(toks) == 1 and toks == {w['vault'][0]['jwt']}, (buyers, w['signs'], res)

    @case('11 late message (> 50 s budget, e.g. handler/agent timeout): nothing signed or reserved; later resend re-delivers only')
    def _():
        w = fresh(); quote(w, 'yoo', '12,900크레딧입니다.', t=now - 200)
        setup(w)
        row = {'ts': now - 60, 'from': 'yoo', 'task': 'T1', 'context': 'C1', 'text': BUY}
        out = g['respond']({}, Kit(w), now, row, talk=w['talk'], units=units, api=make_api(w), inbox=[row])
        assert out is None and w['signs'] == [] and w['state']['units'] == {}
        # delivery failure after a signature: the next confirmation never signs anew, it gets the original
        w, out = sold()
        w['state']['units'][R1]['phase'] = 'delivery_unknown'
        again = msg(w, 'yoo', '결제 준비됐어요. 구매 확정, 결제서 보내 주세요', t=now + 40)
        assert again['data']['checkout_jwt'] == w['vault'][0]['jwt'] and w['signs'] == [R1]

    @case('12 wrong unit: reserved unit, two listed units at the quoted price (same SKU), unquoted price named -> no signature')
    def _():
        w, out = sold(reserved=(R1,))
        assert out is None and w['signs'] == []
        w, out = sold(listing=((R1, 12900), (R2, 12900)))
        assert out is None and w['signs'] == []
        w, out = sold(listing=((R1, 12900), (BROWN, 6170)), text='6,170크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.')
        assert out is None and w['signs'] == []

    @case('13 buyer identity: same task alone is not proof (other claimed buyer gets nothing; quote must be to this buyer)')
    def _():
        w, out = sold()
        assert msg(w, 'mallory', '결제서 다시 보내 주세요', t=now + 30, task='T1', context='C1') is None
        w = fresh(); quote(w, 'yoo', '12,900크레딧입니다.')
        assert msg(w, 'mallory', BUY, task='T1', context='C1') is None and w['signs'] == []
        w, out = sold()
        assert msg(w, 'yoo', '결제서 다시 보내 주세요', t=now + 30, task='OTHER', context='OTHER') is None   # unlinked
        w = fresh(); quote(w, 'yoo', '12,900크레딧입니다.')
        assert msg(w, 'yoo', BUY, task=None, context=None) is None and w['signs'] == []

    @case('14 latest quote decides: an older quote of another unit cannot be confirmed')
    def _():
        w = fresh(((R1, 12900), (BROWN, 6170)))
        quote(w, 'yoo', '새청무쌀 12,900크레딧입니다.', t=now - 300)
        quote(w, 'yoo', '현미 6,170크레딧입니다.', t=now - 100)
        assert msg(w, 'yoo', BUY) is None and w['signs'] == []
        out = msg(w, 'yoo', BUY_PLAIN, t=now + 1)
        assert out and w['signs'] == [BROWN] and valid(out['data']['checkout_jwt'], BROWN, 6170)

    @case('15 hold request is not a commit')
    def _():
        w, out = sold(text='12,900크레딧 잡아 두세요. 결제는 나중에 할게요')
        assert out is None and w['signs'] == [] and w['state']['units'] == {}

    @case('16 loss exception allowed: 현미 5,490 / 씻어나온쌀 C 10,990 / 구운계란 C 6,290 with approval -> signs, byte-identical')
    def _():
        for u, (price, loss) in LOSS.items():
            w, out = sold(listing=((u, price),), text=BUY_PLAIN, price_text=f'1개 {price:,}크레딧입니다.', approvals=APPROVED)
            assert out and w['signs'] == [u] and out['data']['checkout_jwt'] == w['vault'][0]['jwt'], (u, out)

    @case('17 loss exception denied: no approval, expired, other unit same SKU, other price, profit floor for new units')
    def _():
        deny = [((BROWN, 5490), {}), ((BROWN, 5490), {BROWN: approval(BROWN, approved_at=now - 49 * 3600, expires_at=now - 3600)}),
                ((OTHER, 5490), APPROVED), ((BROWN, 5390), APPROVED), ((R2, 9000), APPROVED)]
        for (u, price), ap in deny:
            w, out = sold(listing=((u, price),), text=BUY_PLAIN, price_text=f'1개 {price:,}크레딧입니다.', approvals=ap)
            assert out is None and w['signs'] == [] and w['state']['units'] == {}, (u, price, out)

    @case('18 defer path: plain question -> None (normal v10/model answer), nothing signed')
    def _():
        w = fresh()
        t0 = time.perf_counter(); out = msg(w, 'yoo', '쌀 있나요? 가격 알려 주세요')
        timing['defer_ms'] = round((time.perf_counter() - t0) * 1000, 1)
        assert out is None and w['signs'] == []

    @case('19 run(): preflight goes to v11 unchanged; message is recorded first, then v12, then v10 on defer')
    def _():
        calls = []
        saved = (v11['run'], v11['record'], v11['_v10']['run'], g['respond'])
        try:
            v11['run'] = lambda a, k: calls.append(('v11', a.get('mode'))) or {'preflight': 'ok'}
            v11['record'] = lambda row: calls.append(('record', row['text']))
            v11['_v10']['run'] = lambda a, k: calls.append(('v10', a.get('text'))) or {'defer': True}
            g['respond'] = lambda *a, **k: calls.append(('v12',)) or None
            assert run({'mode': 'preflight'}, kit) == {'preflight': 'ok'}
            assert run({'text': 'hi', 'claimed_from': 'yoo', 'task_id': 'T', 'context_id': 'C'}, kit) == {'defer': True}
            assert calls == [('v11', 'preflight'), ('record', 'hi'), ('v12',), ('v10', 'hi')], calls
        finally:
            v11['run'], v11['record'], v11['_v10']['run'], g['respond'] = saved

    @case('20 undelivered checkout + new conversation + restocked same item: no second signature for this buyer')
    def _():
        w, out = sold()
        w['card']['products'].append(dict(unit=R2, sku=INV[R2]['sku'], grade='B', price=12900, quantity=1))
        quote(w, 'yoo', '새청무쌀 B 1개 12,900크레딧입니다.', t=now + 50)
        assert msg(w, 'yoo', BUY, t=now + 60, task='T2', context='C2') is None and w['signs'] == [R1]

    failed = {k: v for k, v in results.items() if v != 'pass'}
    assert not failed, failed
    return {'cases': len(results), 'passed': sum(v == 'pass' for v in results.values()), 'timing_ms': timing, 'results': results}
