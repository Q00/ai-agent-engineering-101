"""egg_catalog_reply v15 test (= v13 suite run on v15, case 23 without the bare-request refusal that v15 changes on purpose,
plus case 24 for the new rule and the v14 texts). Original v13 header:
egg_catalog_reply v13 test: v12 suite (-> v11, checkout v10 -> v9 ... v6) regression, then the first-reply commit:
explicit first-message purchases sign once and deliver the byte-identical vault original; inquiries, conditional
wording, price/grade/name mismatch, several candidates, reserved stock, existing quotes or reservations, late messages,
cancels and unapproved losses never sign; concurrency, duplicates and re-delivery keep one signature. Generated test
wallet, in-memory state; no shop key, no transfer, no real file writes. Each case is reported as pass or the cause."""
import hashlib
import threading
import time
import traceback
from pathlib import Path
from runpy import run_path
from sys import path

MO = ('네, 더알찬곡물 국산 현미 2kg 1봉, B등급, 5,490크레딧, 소비기한 2026-12-24 03:48 KST 조건으로 구매 확정합니다. '
      '서명된 결제서를 부탁드립니다.')
MO_FIRST = ('안녕하세요. 밥에 섞을 국산 현미 2kg와 배드민턴 셔틀콕이 필요합니다. 오늘 실제 재고가 있으면 정확한 상품명, 수량, 등급, '
            '가격, 소비기한을 알려주세요. 조건이 맞으면 결제서 부탁드립니다.')
JEON = ('안녕하세요. 집에 쓸 실내용 탈취제가 필요해서요. 섬유 향기 탈취제 같은 제품 오늘 실제 재고 있나요? 상품명, 등급, 가격과 '
        '반려견 공간 주변에 사용해도 되는지 확인 부탁드려요. 조건 확인되는 것만 살게요.')
YOO = ('결제서 서명이 상점 지갑과 일치하지 않아 결제가 거절됐어요. 같은 상품·가격 조건으로 유효하게 서명된 결제서 원본을 '
       '다시 보내 주세요. 서명 확인 전에는 결제하지 않겠습니다.')
RICE_NAME = '독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종'


def test(run, kit):
    g = run.__globals__
    assert g['first_reply'].__code__.co_filename.endswith('v13-first-reply/logic.py')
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

    @case('regression: egg_catalog_reply v12 suite (-> v11, checkout v10 -> v9, v8, v7, v6)')
    def _():
        v12 = run_path('a2a-catalog-runtime/v12-direct-checkout/logic.py')
        out = run_path('a2a-catalog-runtime/v12-direct-checkout/test.py')['test'](v12['run'], kit)
        assert out['passed'] == out['cases'], out

    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from maroo import Wallet
    from market_kit import jwt_payload, jwt_sign
    wallet = Wallet.generate()
    v12 = g['_v12']
    c = v12['co']()
    assert c['locked_call'].__code__.co_filename.endswith('v10-loss-exception/logic.py')
    v9, v11 = c['_v9'], v12['_v11']
    now = 1_796_650_000
    R1, R2, BROWN, EGG, RICEC, PORK, OTHER = ('u-0000000000r1', 'u-0000000000r2', 'u-63d02a05e023', 'u-66b2ba910464',
                                                'u-9d491f8f79ba', 'u-57049c3b484e', 'u-0000000000aa')
    INV = {R1: dict(sku='G08f8a849', grade='B', cost=9858, name=RICE_NAME),
           R2: dict(sku='G08f8a849', grade='B', cost=10040, name=RICE_NAME),
           BROWN: dict(sku='G2b27288a', grade='B', cost=5897, name='현미'),
           EGG: dict(sku='G058ae9cc', grade='C', cost=6412, name='[파손보상] 맥반석에 느리게 구운계란 대란 30구 + 소금포함'),
           RICEC: dict(sku='G0467ce40', grade='C', cost=10785, name='2026년 햅쌀 씻어나온쌀 5kg 상등급'),
           PORK: dict(sku='G6e208aec', grade='B', cost=8734, name='[도드람한돈] 생 삼겹살 구이용 500g'),
           OTHER: dict(sku='G2b27288a', grade='B', cost=5897, name='현미')}
    units = [dict(unit=u, sku=r['sku'], grade=r['grade'], cost=r['cost'], cert='c-' + u, expires_at=now + 900_000) for u, r in INV.items()]
    LOSS = {BROWN: (5490, 671), RICEC: (10990, 114), EGG: (6290, 394)}

    def approval(u, **kw):
        e = dict(unit=u, sku=INV[u]['sku'], price=LOSS[u][0], max_loss=LOSS[u][1], approved_at=now - 3600,
                 expires_at=now + 44 * 3600, approved_by='user 12/07 20:3x')
        e.update(kw)
        return e
    APPROVED = {u: approval(u) for u in LOSS}
    LIVE = ((R1, 12900), (BROWN, 5490), (EGG, 6290), (RICEC, 10990), (PORK, 9410))

    def fresh(listing=LIVE, approvals=None, reserved=()):
        w = dict(state=dict(units={}, dirty={}, events={}, alerts={}), signs=[], vault=[], inbox_file=[], talk=[], inbox=[],
                 audit=[], lock=threading.Lock(), approvals=APPROVED if approvals is None else approvals,
                 card={'products': [dict(unit=u, sku=INV[u]['sku'], grade=INV[u]['grade'], name=INV[u]['name'], price=p, quantity=1)
                                    for u, p in listing]})
        for u in reserved:
            w['state']['units'][u] = dict(phase='delivery_unknown', reference='ref-x', buyer='someone', sku=INV[u]['sku'], price=12900)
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
        g['audit'] = w['audit'].append
        c['locked_call'].__globals__['load_approvals'] = lambda path=None: dict(w['approvals'])

    def msg(w, buyer, text, t=now, task='T1', context='C1'):
        """One buyer message through v13 exactly as run() handles it after recording."""
        setup(w)
        row = {'ts': t, 'from': buyer, 'task': task, 'context': context, 'text': text}
        w['inbox'].append(row)
        w['inbox_file'].append(row)
        return g['respond']({'text': text, 'claimed_from': buyer}, Kit(w), t, row, talk=w['talk'], units=units,
                            api=make_api(w), inbox=list(w['inbox']))

    RICE_BUY = '독도사랑 새청무 쌀 5kg B등급 1개 12,900크레딧에 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.'
    valid = lambda tok, unit, price: (jwt_payload(tok, wallet.address) or {}).get('unit') == unit and jwt_payload(tok, wallet.address)['price'] == price
    sha = lambda s: hashlib.sha256(s.encode()).hexdigest()

    def no_sign(w, out, why=''):
        assert out is None and w['signs'] == [] and w['state']['units'] == {} and w['vault'] == [], (why, out, w['signs'])

    @case('1 first message, explicit product + grade + card price + immediate purchase -> one signature by the handler')
    def _():
        w = fresh()
        t0 = time.perf_counter(); out = msg(w, 'kim', RICE_BUY); timing['first_reply_commit_ms'] = round((time.perf_counter() - t0) * 1000, 1)
        assert out and out['state'] == 'completed' and w['signs'] == [R1], out
        assert valid(out['data']['checkout_jwt'], R1, 12900) and '12,900크레딧' in out['reply'] and 'B등급' in out['reply']
        assert w['state']['units'][R1]['buyer'] == 'kim' and w['state']['units'][R1]['phase'] == 'delivery_unknown'
        assert w['audit'] and w['audit'][0]['first_reply_commit'] == R1 and w['audit'][0]['evidence'] == 'card listing'

    @case('2 delivered token byte- and sha256-identical to the vault original and the reservation digest')
    def _():
        w = fresh(); out = msg(w, 'kim', RICE_BUY)
        tok = out['data']['checkout_jwt']
        assert tok.encode() == w['vault'][0]['jwt'].encode() and sha(tok) == sha(w['vault'][0]['jwt'])
        assert '0x' + sha(tok) == w['state']['units'][R1]['digest'] == w['vault'][0]['digest']

    @case('3 모경수 real sentence (현미 B 5,490, approved loss) -> signs once; his first inquiry sentence never signs')
    def _():
        w = fresh(); out = msg(w, '모경수-0595', MO)
        assert out and w['signs'] == [BROWN] and out['data']['checkout_jwt'] == w['vault'][0]['jwt'], out
        w = fresh(); no_sign(w, msg(w, '모경수-0595', MO_FIRST), 'MO_FIRST')

    @case('4 전웅수 real sentence ("조건 확인되는 것만 살게요") and plain inquiries -> no signature')
    def _():
        for text in (JEON, '쌀 있나요? 가격 알려 주세요', '새청무 쌀 B등급 12,900크레딧 맞나요?',
                     '독도사랑 새청무 쌀 B등급 12,900크레딧, 재고 있으면 살게요. 결제서 보내 주세요',
                     '독도사랑 새청무 쌀 B등급 12,900크레딧 확인되면 구매 확정할게요. 결제서 보내 주세요',
                     '독도사랑 새청무 쌀 B등급 12,900크레딧 조건이 맞으면 구매 확정, 결제서 보내 주세요',
                     '독도사랑 새청무 쌀 B등급 12,900크레딧 살지 고민 중이에요. 결제서 보내 주세요',
                     '독도사랑 새청무 쌀 B등급 12,900크레딧 살게요'):           # no immediate payment / checkout request
            w = fresh(); no_sign(w, msg(w, 'kim', text), text)

    @case('5 price not named, wrong price, two prices -> no signature')
    def _():
        for text in ('독도사랑 새청무 쌀 B등급 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.',
                     '독도사랑 새청무 쌀 B등급 11,500크레딧에 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.',
                     '독도사랑 새청무 쌀 B등급 12,900크레딧, 현미 5,490크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제'):
            w = fresh(); no_sign(w, msg(w, 'kim', text), text)

    @case('6 grade missing or different -> no signature')
    def _():
        for text in ('독도사랑 새청무 쌀 12,900크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.',
                     '독도사랑 새청무 쌀 A등급 12,900크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.'):
            w = fresh(); no_sign(w, msg(w, 'kim', text), text)

    @case('7 product name not matching the listing at that price/grade -> no signature')
    def _():
        w = fresh(); no_sign(w, msg(w, 'kim', '셔틀콕 B등급 12,900크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.'))
        w = fresh(); no_sign(w, msg(w, 'kim', '삼겹살 B등급 12,900크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.'))

    @case('8 several candidates (two rice units at 12,900 B) -> no signature (normal path)')
    def _():
        w = fresh(((R1, 12900), (R2, 12900))); no_sign(w, msg(w, 'kim', RICE_BUY))

    @case('9 reserved unit (signed for another buyer) -> no signature')
    def _():
        w = fresh(reserved=(R1,))
        out = msg(w, 'kim', RICE_BUY)
        assert out is None and w['signs'] == [] and w['vault'] == [] and set(w['state']['units']) == {R1}

    @case('10 concurrency: two buyers for one unit, one buyer twice at once -> exactly one signature')
    def _():
        for buyers in (('kim', 'lee'), ('kim', 'kim')):
            w = fresh(); setup(w); res = []
            rows = [{'ts': now - i * 0.5, 'from': b, 'task': f'T{i}', 'context': f'C{i}', 'text': RICE_BUY} for i, b in enumerate(buyers)]
            w['inbox'].extend(rows); w['inbox_file'].extend(rows)
            api = make_api(w)

            def one(row):
                res.append(g['respond']({}, Kit(w), now, row, talk=w['talk'], units=units, api=api, inbox=list(w['inbox'])))
            ts = [threading.Thread(target=one, args=(r,)) for r in rows]
            [t.start() for t in ts]; [t.join() for t in ts]
            toks = {r['data']['checkout_jwt'] for r in res if r and r.get('data')}
            assert w['signs'] == [R1] and toks == {w['vault'][0]['jwt']}, (buyers, w['signs'], res)

    @case('11 duplicate: same first message again -> original re-delivered (v12), never a second signature')
    def _():
        w = fresh(); out = msg(w, 'kim', RICE_BUY)
        again = msg(w, 'kim', RICE_BUY, t=now + 5)
        assert again['data']['checkout_jwt'] == out['data']['checkout_jwt'] and w['signs'] == [R1]
        assert g['first_reply']({}, Kit(w), now + 6, w['inbox'][0], talk=w['talk'], units=units, api=make_api(w), inbox=w['inbox']) is None
        assert w['signs'] == [R1]

    @case('12 re-delivery and 유태희 sentence after a first-reply checkout -> same bytes, no new signature')
    def _():
        w = fresh(); out = msg(w, 'kim', RICE_BUY)
        t0 = time.perf_counter(); again = msg(w, 'kim', '결제서 다시 보내 주세요', t=now + 30)
        timing['redelivery_ms'] = round((time.perf_counter() - t0) * 1000, 1)
        assert again['data']['checkout_jwt'].encode() == w['vault'][0]['jwt'].encode() and w['signs'] == [R1]
        again = msg(w, 'kim', YOO, t=now + 40)
        assert again and again['data']['checkout_jwt'] == w['vault'][0]['jwt'] and w['signs'] == [R1]

    @case('13 real cancel: in the first message, and after signing (no re-delivery, no new signature)')
    def _():
        w = fresh(); no_sign(w, msg(w, 'kim', RICE_BUY + ' 아니 취소할게요, 구매 안 할게요'))
        w = fresh(); msg(w, 'kim', RICE_BUY)
        for text in ('구매 취소할게요, 결제서 필요 없어요', '안 살게요 결제서 보내지 마세요'):
            assert msg(w, 'kim', text, t=now + 30) is None
        assert w['signs'] == [R1]

    @case('14 loss exception: 3 approved units at the approved price sign; unapproved / expired / other unit / other price do not')
    def _():
        texts = {BROWN: MO, RICEC: '2026년 햅쌀 씻어나온쌀 5kg C등급 10,990크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.',
                 EGG: '맥반석 구운계란 30구 C등급 6,290크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.'}
        for u, text in texts.items():
            w = fresh(); out = msg(w, 'kim', text)
            assert out and w['signs'] == [u] and out['data']['checkout_jwt'] == w['vault'][0]['jwt'], (u, out)
        w = fresh(approvals={}); no_sign(w, msg(w, 'kim', MO), 'no approval')
        w = fresh(approvals={BROWN: approval(BROWN, approved_at=now - 49 * 3600, expires_at=now - 3600)}); no_sign(w, msg(w, 'kim', MO), 'expired')
        w = fresh(((OTHER, 5490),)); no_sign(w, msg(w, 'kim', MO), 'other unit same SKU')
        w = fresh(((BROWN, 5390),)); no_sign(w, msg(w, 'kim', MO.replace('5,490', '5,390')), 'other price')
        w = fresh(((PORK, 8000),)); no_sign(w, msg(w, 'kim', '삼겹살 B등급 8,000크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.'), 'profit floor')

    @case('15 existing quote to this buyer -> v12 quote path decides (first-reply path stays out)')
    def _():
        w = fresh(((R1, 12900), (BROWN, 5490)))
        w['talk'].append({'ts': now - 100, 'from': 'kim', 'text': '현미?', 'reply': '현미 B 5,490크레딧입니다.', 'by': 'mind'})
        no_sign(w, msg(w, 'kim', RICE_BUY))                       # latest quote is 현미: rice is not signed

    @case('16 existing reservation of this buyer (new conversation) -> no second signature')
    def _():
        w = fresh(); msg(w, 'kim', RICE_BUY)
        assert msg(w, 'kim', MO, t=now + 60, task='T2', context='C2') is None and w['signs'] == [R1]

    @case('17 buyer identity: unlinked message (no task/context) -> no signature')
    def _():
        w = fresh(); no_sign(w, msg(w, 'kim', RICE_BUY, task=None, context=None))

    @case('18 late message (> 50 s budget) -> nothing signed or reserved')
    def _():
        w = fresh(); setup(w)
        row = {'ts': now - 60, 'from': 'kim', 'task': 'T1', 'context': 'C1', 'text': RICE_BUY}
        w['inbox_file'].append(row)
        out = g['respond']({}, Kit(w), now, row, talk=w['talk'], units=units, api=make_api(w), inbox=[row])
        no_sign(w, out)

    @case('19 card price differs from the certified listing / unit missing from certified inventory -> no signature')
    def _():
        w = fresh(); setup(w)
        row = {'ts': now, 'from': 'kim', 'task': 'T1', 'context': 'C1', 'text': RICE_BUY}
        w['inbox_file'].append(row)
        out = g['respond']({}, Kit(w), now, row, talk=w['talk'], units=[u for u in units if u['unit'] != R1], api=make_api(w), inbox=[row])
        no_sign(w, out)

    @case('20 vault mismatch after signing -> no checkout sent from the handler')
    def _():
        w = fresh(); setup(w)
        v9['vault_append'] = lambda row: w['vault'].append(dict(row, jwt=row['jwt'][:-2] + 'AA'))
        row = {'ts': now, 'from': 'kim', 'task': 'T1', 'context': 'C1', 'text': RICE_BUY}
        w['inbox_file'].append(row)
        out = g['first_reply']({}, Kit(w), now, row, talk=w['talk'], units=units, api=make_api(w), inbox=[row])
        assert out == {'reply': v12['SAY_ASK'], 'state': 'input_required'} and w['signs'] == [R1], out

    @case('21 no automatic release: a signed first-reply reservation stays after hours (no expiry in the checkout)')
    def _():
        w = fresh(); msg(w, 'kim', RICE_BUY)
        assert msg(w, 'lee', RICE_BUY, t=now + 7200, task='T9', context='C9') is None
        assert w['signs'] == [R1] and w['state']['units'][R1]['buyer'] == 'kim'
        assert 'release' not in Path('a2a-catalog-runtime/v13-first-reply/logic.py').read_text().split('"""', 2)[2]

    @case('22 defer path timing: plain question -> None quickly; run() order preflight / record / v13 / v10')
    def _():
        w = fresh()
        t0 = time.perf_counter(); out = msg(w, 'kim', '쌀 있나요? 가격 알려 주세요')
        timing['defer_ms'] = round((time.perf_counter() - t0) * 1000, 1)
        assert out is None and w['signs'] == []
        calls = []
        saved = (v11['run'], v11['record'], v11['_v10']['run'], g['respond'])
        try:
            v11['run'] = lambda a, k: calls.append(('v11', a.get('mode'))) or {'preflight': 'ok'}
            v11['record'] = lambda row: calls.append(('record', row['text']))
            v11['_v10']['run'] = lambda a, k: calls.append(('v10', a.get('text'))) or {'defer': True}
            g['respond'] = lambda *a, **k: calls.append(('v13',)) or None
            assert run({'mode': 'preflight'}, kit) == {'preflight': 'ok'}
            assert run({'text': 'hi', 'claimed_from': 'kim', 'task_id': 'T', 'context_id': 'C'}, kit) == {'defer': True}
            assert calls == [('v11', 'preflight'), ('record', 'hi'), ('v13',), ('v10', 'hi')], calls
        finally:
            v11['run'], v11['record'], v11['_v10']['run'], g['respond'] = saved

    @case('23 handler pre-checks stop before checkout is even called (defence in depth, not only v9/v7 refusals)')
    def _():
        calls, real = [], c['locked_call']
        c['locked_call'] = lambda *a, **k: calls.append(a[0].get('unit')) or real(*a, **k)
        try:
            cases = [('purchase without immediate payment', fresh(), units, '독도사랑 새청무 쌀 B등급 12,900크레딧 살게요'),
                     ('hold only', fresh(), units, '독도사랑 새청무 쌀 B등급 12,900크레딧 구매 확정, 잡아 두세요. 결제는 나중에 할게요'),
                     ('two prices', fresh(), units, '독도사랑 새청무 쌀 B등급 12,900크레딧, 현미 5,490크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제'),
                     ('wrong price', fresh(), units, '독도사랑 새청무 쌀 B등급 11,500크레딧에 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.'),
                     ('not certified', fresh(), [u for u in units if u['unit'] != R1], RICE_BUY)]
            w = fresh()
            w['state']['units'][R1] = dict(phase='held', reference='ref-x', buyer='someone', sku=INV[R1]['sku'], price=12900)
            cases.append(('journal reserved, card still 1', w, units, RICE_BUY))
            for why, w, us, text in cases:
                setup(w)
                row = {'ts': now, 'from': 'kim', 'task': 'T1', 'context': 'C1', 'text': text}
                w['inbox_file'].append(row)
                out = g['first_reply']({}, Kit(w), now, row, talk=w['talk'], units=us, api=make_api(w), inbox=[row])
                assert out is None and calls == [] and w['signs'] == [], (why, calls, out)
        finally:
            c['locked_call'] = real

    @case('24 v15: exact product + grade + current price + clear checkout request signs in the first answer; questions, conditions, deferral, hold, wrong price, mixed inquiry, existing reservation do not')
    def _():
        WALLET14 = '0xc7C70F89236C7EF4aFfe6cf3cF9aAA60DDff2D76'
        for text in ('독도사랑 새청무 쌀 B등급 12,900크레딧 결제서 보내 주세요',
                     '새청무 쌀 5kg B등급 12,900원 결제서 부탁드립니다.',
                     '독도사랑 새청무 쌀 5kg B등급 12,900원 서명된 결제서 발급해 주세요'):
            w = fresh(); out = msg(w, 'park', text)
            assert out and out['state'] == 'completed' and w['signs'] == [R1], (text, out)
            tok = out['data']['checkout_jwt']
            assert valid(tok, R1, 12900) and tok.encode() == w['vault'][0]['jwt'].encode(), text
            assert '0x' + sha(tok) == w['state']['units'][R1]['digest'], text
            assert 'data.checkout_jwt' in out['reply'] and '그대로' in out['reply'] and WALLET14 in out['reply'] and 'buy(' not in out['reply']
        for why, text in (
                ('stock question', '독도사랑 새청무 쌀 B등급 12,900원 재고 있나요? 있으면 결제서 부탁드려요'),
                ('conditional', '독도사랑 새청무 쌀 B등급 12,900원 확인되면 결제서 보내 주세요'),
                ('price question', '독도사랑 새청무 쌀 B등급 12,900원 맞나요? 가격 알려 주세요'),
                ('deferred', '독도사랑 새청무 쌀 B등급 12,900원 결제서는 내일 보내 주세요'),
                ('pay later', '독도사랑 새청무 쌀 B등급 12,900원 결제서 부탁해요. 결제는 나중에 할게요'),
                ('hold', '독도사랑 새청무 쌀 B등급 12,900원 예약만 해 두세요. 결제서 부탁'),
                ('wrong price', '독도사랑 새청무 쌀 B등급 11,500원 결제서 보내 주세요'),
                ('no grade', '독도사랑 새청무 쌀 12,900원 결제서 보내 주세요'),
                ('cancel', '독도사랑 새청무 쌀 B등급 12,900원 결제서 보내 주세요. 아니 취소할게요'),
                ('정명자 04:03 mixed inquiry', '안녕하세요. 게시판에서 독도사랑 새청무 쌀 5kg B등급 12,900원이라고 봤어요. 지금 실제 재고와 소비기한, 등급, 가격이 맞는지 확인해 주시고, 조건 그대로 가게 지갑 서명된 결제서 부탁드려요. 두부나 청국장도 취급하시면 재고와 가격 알려주세요.')):
            w = fresh(); out = msg(w, 'park', text)
            no_sign(w, out, why)
        w = fresh(); first = msg(w, 'park', '독도사랑 새청무 쌀 B등급 12,900크레딧 결제서 보내 주세요')
        again = msg(w, 'park', '독도사랑 새청무 쌀 B등급 12,900크레딧 결제서 보내 주세요', t=now + 20, task='T9', context='C9')
        assert w['signs'] == [R1] and (again is None or again.get('data', {}).get('checkout_jwt') == first['data']['checkout_jwt']), again
        w = fresh(); outs = []
        ths = [threading.Thread(target=lambda b=b: outs.append(msg(w, b, '독도사랑 새청무 쌀 B등급 12,900크레딧 결제서 보내 주세요', task='T' + b, context='C' + b))) for b in ('a', 'b', 'c')]
        [t.start() for t in ths]; [t.join() for t in ths]
        assert w['signs'] == [R1], w['signs']

    failed = {k: v for k, v in results.items() if v != 'pass'}
    assert not failed, failed
    return {'cases': len(results), 'passed': sum(v == 'pass' for v in results.values()), 'timing_ms': timing, 'results': results}
