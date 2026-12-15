"""egg_catalog_reply v19 test: the whole v17 suite (-> v16 -> v15 ... checkout v10 regression), then the exact-request
fast path. Generated test wallet, in-memory journal/card/vault/inbox; no network, no file writes, no shop key.
Each case is reported as pass or its cause."""
import hashlib
import threading
import traceback
from pathlib import Path
from runpy import run_path
from sys import path

NOW = 1_796_808_261
DEO, KIM, KAL, CAB, POT, PAN, KLX, RICE, WAT, FR1, FR2 = (
    'u-858d6669de7c', 'u-4527209d3b88', 'u-e31c02394e65', 'u-5217ce42a830', 'u-a7ff6f5b0544', 'u-65be2521e8fd',
    'u-65a6453b5ee9', 'u-88e51ce8ee05', 'u-e53d79507f63', 'u-159d8c3638ff', 'u-481558d6080c')
INV = {DEO: ('G1e36ccae', '코코도르 섬유 향기 탈취제 500ml X 2개 (룸스프레이 섬유향수)', 'B', 4685, None, 8900),
       KIM: ('G02f9f99c', '한상궁김치 총각김치 2kg/단단한 알타리 무김치', 'C', 5938, NOW + 243_929, 8900),
       KAL: ('G180066f2', '[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)', 'C', 4078, NOW + 450_825, 5900),
       CAB: ('Gf971dd82', '2개 PD 25W CtoC 2M 초고속 롱 케이블 핸드폰 노트북 충전', 'A', 4065, None, 5900),
       POT: ('G46040dc6', '[모던하우스] ON 슈가쿡 세라믹코팅 인덕션겸용 편수 냄비 3P세트 14 16 20CM', 'A', 24144, None, 29900),
       PAN: ('Gb09cd76b', '[모던하우스] ON 비스트로 프라이팬 IH 24cm', 'B', 10554, None, 14900),
       KLX: ('Ge7c7a1f6', '크리넥스 3겹 데코&소프트 와이드 35mX24롤', 'C', 13082, None, 14900),
       RICE: ('G08f8a849', '독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종', 'B', 10032, NOW + 1_704_299, 14900),
       WAT: ('G00b8acf0', '[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)', 'B', 2600, NOW + 1_945_000, 3600),
       FR1: ('G0176d541', '천일식품 햄야채볶음밥 250g x 10봉', 'C', 8496, NOW + 432_000, 9800),       # 12/14
       FR2: ('G0176d541', '천일식품 햄야채볶음밥 250g x 10봉', 'C', 8496, NOW + 777_600, 9800)}       # 12/18
UNITS = [dict(unit=u, sku=s, name=n, grade=g, cost=c, expires_at=e, cert='c-' + u, category='') for u, (s, n, g, c, e, _) in INV.items()]

JEON_1 = '코코도르 섬유 향기 탈취제 500ml X 2개 B등급 8,900크레딧 구매할게요. 해당 상품의 서명 결제서 보내주세요.'
JEON_2 = '코코도르 섬유 향기 탈취제 500ml X 2개 B등급 8,900크레딧 결제서 보내 주세요.'
JEON_3 = '코코도르 섬유 향기 탈취제 500ml X 2개 B등급 8,900크레딧, 결제서 보내 주세요.'
SEO_1 = ('칼국수 3인세트 C등급 5,900크레딧을 살까 하는데, 소비기한 12/14 23:38이 현재 기준 얼마나 남았는지 확인해 주시고, '
         '상품명·등급·가격이 정확히 같은 가게 지갑 서명 결제서를 보내 주세요.')
SEO_2 = ('아까 문의드린 칼국수 3인세트 C등급 5,900크레딧의 소비기한이 현재 얼마나 남았는지와, 상품명·등급·가격이 일치하는 가게 '
         '지갑 서명 결제서를 보내 주세요.')
CHOI = ('냄비 세트 A등급 29,900크레딧, 프라이팬 B등급 14,900크레딧으로 사겠습니다. 두 상품 각각 서명된 결제서 보내 주세요. '
        '생수는 소비기한이 01/01로만 나와 있는데 정확한 연도와 남은 기한도 알려주세요.')
QUOTE = {'ts': NOW - 7, 'from': '전웅수-a438', 'text': '탈취제 재고', 'by': 'tool',
         'reply': '- 코코도르 섬유 향기 탈취제 · B등급 · 8,900크레딧 · 1개\n- 칼국수 · C등급 · 5,900크레딧 · 1개'}
NEVER = ('코코도르 탈취제 B등급 8,900크레딧 재고 있나요? 있으면 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 맞으면 살게요. 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 확인되면 구매할게요. 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧인데 8,000크레딧으로 깎아 주시면 살게요. 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧, 할인 가능하면 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 더 싸게 안 되나요? 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 결제서 보내 주세요. 아니 그냥 취소할게요.',
         '코코도르 탈취제 B등급 8,900크레딧 잡아 두세요. 결제서는 나중에 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 내일 살게요. 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 살지 고민 중이에요. 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧, 반려견 주변에 써도 안전한가요? 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 2개 살게요. 결제서 보내 주세요.',
         '코코도르 탈취제 8,900크레딧 살게요. 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,500크레딧 살게요. 결제서 보내 주세요.',
         '한상궁김치 총각김치 B등급 8,900크레딧 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 살게요.',
         '코코도르 탈취제 B등급 8,900크레딧 입금했어요. 결제서 다시 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧, 소비기한이 3일 이상 남았으면 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 확인 전에는 결제하지 않겠습니다. 결제서 보내 주세요.',
         '코코도르 탈취제 B등급 8,900크레딧 또는 김치 C등급 8,900크레딧 결제서 보내 주세요.')


def test(run, kit):
    g = run.__globals__
    results = {}

    def case(name):
        def deco(fn):
            try:
                fn()
                results[name] = 'pass'
            except Exception as exc:
                results[name] = f'FAIL: {type(exc).__name__}: {exc}'[:300] + ' @ ' + traceback.format_exc().splitlines()[-3].strip()[:120]
            return fn
        return deco

    @case('regression: egg_catalog_reply v17 suite on the v17 run (-> v16 -> v15 ... checkout v10)')
    def _():
        out = run_path('a2a-catalog-runtime/v17-name-redeliver/test.py')['test'](g['_v17']['run'], kit)
        assert out['passed'] == out['cases'], out

    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from maroo import Wallet
    from market_kit import jwt_payload, jwt_sign
    wallet = Wallet.generate()
    p = g['chain']()
    v13, v12, v11 = p['v13'], p['v12'], p['v11']
    c = v12['co']()
    v9 = c['_v9']
    saved = {'v9': {k: v9[k] for k in ('guarded', 'vault_rows', 'vault_append', 'read_rows')}, 'record': v11['record'],
             'audit': v13['audit'], 'cand': v13['candidate'], 'approvals': c['locked_call'].__globals__['load_approvals']}

    def fresh(listed=(DEO, KIM, KAL, CAB, POT, PAN, KLX, RICE, WAT), reserved=(), holders=()):
        w = dict(state=dict(version=1, units={}, dirty={}, alerts={}), signs=[], vault=[], inbox=[], audit=[], lock=threading.Lock(),
                 card={'products': [dict(unit=u, sku=INV[u][0], name=INV[u][1], grade=INV[u][2], price=INV[u][5], quantity=1) for u in listed]})
        for u in reserved:
            w['state']['units'][u] = dict(phase='delivery_unknown', buyer='someone', sku=INV[u][0], grade=INV[u][2], price=INV[u][5])
            next(q for q in w['card']['products'] if q['unit'] == u)['quantity'] = 0
        for who in holders:
            w['state']['units']['u-other'] = dict(phase='delivery_unknown', buyer=who, sku='Gx', grade='B', price=1000)
        return w

    def api(w):
        class Lock:
            def __enter__(self): w['lock'].acquire()
            def __exit__(self, *a): w['lock'].release()

        def listing(unit, sku, grade, pr, allow_reserved=False):
            rows = [q for q in w['card']['products'] if q['unit'] == unit and q['sku'] == sku and q['grade'] == grade and q['price'] == pr]
            if len(rows) != 1 or rows[0]['quantity'] not in ((0, 1) if allow_reserved else (1,)):
                raise ValueError('public price or stock mismatch')
            return rows[0]

        def hold(state, unit, lst, r, t, route, buyer, profit):
            if unit in state['units']:
                raise ValueError('unit is already reserved')
            e = dict(phase='held', reference=f'ref-{unit}', until=t + 1800, price=lst['price'], route=route, sku=r['sku'],
                     grade=r['grade'], buyer=buyer, min_profit=profit)
            state['units'][unit] = e
            lst['quantity'] = 0
            return e

        def begin(state, unit, e, ref, pr, route, args, t):
            if e['phase'] != 'held' or e['reference'] != ref or e['price'] != pr:
                raise ValueError('matching temporary reservation required')
            e['phase'] = 'issuing'

        def finish(state, unit, token, address, t):
            state['units'][unit].update(phase='delivery_unknown', digest='0x' + hashlib.sha256(token.encode()).hexdigest())

        files = {'card.json': lambda: w['card'], 'offers.json': dict, 'offers.archive.json': dict}
        return dict(reservation_lock=Lock, journal=lambda: w['state'], available_listing=listing, create_hold=hold,
                    begin_issuance=begin, finish_issuance=finish, read_json=lambda name: files[name]())

    class Kit:
        name, shop_url = 'quick_shelf', 'https://example.invalid'
        def __init__(self, w): self.w = w
        def address(self, role): return wallet.address
        def sign_jwt(self, payload, role):
            self.w['signs'].append(payload['unit'])
            return jwt_sign(wallet, payload)

    tlock = threading.Lock()

    def setup(w):
        v9['guarded'] = _locked
        v9['vault_rows'] = lambda: list(w['vault'])
        v9['vault_append'] = w['vault'].append
        v9['read_rows'] = lambda p_, *a: list(w['inbox']) if p_ == v9['INBOX'] else []
        v11['record'] = w['inbox'].append
        v13['audit'] = w['audit'].append
        c['locked_call'].__globals__['load_approvals'] = lambda path=None: {}

    def _locked(fn):
        with tlock:
            return fn()

    def msg(w, buyer, text, t=NOW, task='T1', context='C1', talk=(QUOTE,), data=None):
        setup(w)
        args = {'text': text, 'claimed_from': buyer, 'task_id': task, 'context_id': context, 'data': data}
        return g['fast'](args, Kit(w), now=t + 0.5, api=api(w), units=UNITS, talk=list(talk))

    valid = lambda tok, unit, price: (jwt_payload(tok, wallet.address) or {}).get('unit') == unit and jwt_payload(tok, wallet.address)['price'] == price

    def no_sign(w, out, why=''):
        assert out is None and w['signs'] == [] and w['vault'] == [] and w['inbox'] == [], (why, out, w['signs'])
        assert not any(e.get('phase') in ('held', 'issuing') or e.get('buyer') == '전웅수-a438' and u != 'u-other'
                       for u, e in w['state']['units'].items()), (why, w['state'])

    try:
        @case('1 전웅수 18:25/18:26/18:28 after a quote, tie at 8,900 with 총각김치 C -> 탈취제 signed once, byte-identical vault original')
        def _():
            for text in (JEON_1, JEON_2, JEON_3):
                w = fresh()
                out = msg(w, '전웅수-a438', text)
                assert out and out['state'] == 'completed' and w['signs'] == [DEO], (text, out)
                tok = out['data']['checkout_jwt']
                assert valid(tok, DEO, 8900) and tok.encode() == w['vault'][0]['jwt'].encode()
                assert w['state']['units'][DEO]['digest'] == '0x' + hashlib.sha256(tok.encode()).hexdigest()
                assert w['state']['units'][DEO]['buyer'] == '전웅수-a438' and len(w['inbox']) == 1, w['inbox']

        @case('2 서동수 15:19/15:20 (side question on shelf life, tie at 5,900 with the A cable) -> 칼국수 signed, remaining time answered')
        def _():
            for text in (SEO_1, SEO_2):
                w = fresh()
                out = msg(w, '서동수-006e', text, talk=())
                assert out and w['signs'] == [KAL] and valid(out['data']['checkout_jwt'], KAL, 5900), (text, out)
                assert '5일 5시간' in out['reply'] and '2026-12-14' in out['reply'], out['reply']

        @case('3 최인수 17:34 two exact items -> one deterministic answer, no signature, no reservation, water expiry answered')
        def _():
            w = fresh()
            out = msg(w, '최인수-1b8f', CHOI)
            assert out and 'data' not in out and w['signs'] == [] and w['vault'] == [] and w['state']['units'] == {}, out
            assert out['reply'].index('29,900') < out['reply'].index('14,900') and '결제서 보내 주세요' in out['reply']
            assert '몽베스트' in out['reply'] and '2027-01-01' in out['reply'], out['reply']

        @case('4 inquiries, conditionals, negotiation, cancel, hold, deferral, other questions, quantity 2, missing/wrong grade, '
              'price or name, payment reports, alternatives -> None (v17 decides), nothing signed or recorded')
        def _():
            for text in NEVER:
                w = fresh()
                no_sign(w, msg(w, '전웅수-a438', text), text)

        @case('5 reserved unit, buyer holding a reservation, data part, no conversation id -> None')
        def _():
            w = fresh(reserved=(DEO,)); no_sign(w, msg(w, '전웅수-a438', JEON_2), 'reserved')
            w = fresh(holders=('전웅수-a438',)); no_sign(w, msg(w, '전웅수-a438', JEON_2), 'holder')
            w = fresh(); no_sign(w, msg(w, '전웅수-a438', JEON_2, data={'x': 1}), 'data')
            w = fresh(); no_sign(w, msg(w, '전웅수-a438', JEON_2, task=None, context=None), 'unlinked')

        @case('6 the same message again, and a second buyer for the same unit -> no second signature')
        def _():
            w = fresh()
            assert msg(w, '전웅수-a438', JEON_2) and w['signs'] == [DEO]
            assert msg(w, '전웅수-a438', JEON_2, t=NOW + 20) is None and w['signs'] == [DEO]
            assert msg(w, '서동수-006e', JEON_2, t=NOW + 30) is None and w['signs'] == [DEO] and len(w['vault']) == 1

        @case('7 identical listings (two 볶음밥 C 9,800): only the MM/DD written in the message picks one')
        def _():
            base = '천일식품 햄야채볶음밥 250g x 10봉 C등급 9,800크레딧 결제서 보내 주세요.'
            w = fresh(listed=(FR1, FR2)); no_sign(w, msg(w, 'kim', base), 'no date')
            w = fresh(listed=(FR1, FR2)); out = msg(w, 'kim', base.replace('결제서', '소비기한 12/18 07:44 KST 상품 결제서'))
            assert out and w['signs'] == [FR2], out

        @case('8 run(): preflight, non-exact text and any fast-path failure go to v17 unchanged')
        def _():
            saved_v17 = g['_v17']['run']
            saved_fast = g['fast']
            try:
                g['_v17']['run'] = lambda a, k: {'v17': True}
                assert run({'mode': 'preflight', 'text': JEON_2}, kit) == {'v17': True}
                assert run({'text': '탈취제 재고 있나요?', 'claimed_from': 'x', 'task_id': 't'}, kit) == {'v17': True}
                g['fast'] = lambda a, k: (_ for _ in ()).throw(OSError('inventory down'))
                assert run({'text': JEON_2, 'claimed_from': 'x', 'task_id': 't'}, kit) == {'v17': True}
            finally:
                g['_v17']['run'], g['fast'] = saved_v17, saved_fast

        @case('9 isolation: v17 own chain keeps v15 candidate and quote rule; v19 private chain is a separate copy')
        def _():
            live13 = g['_v17']['_v16']['_v15']['_v13']
            assert live13['candidate'] is g['_v17']['_v16']['_v15']['candidate']
            assert live13 is not v13 and live13['_v12']['co']() is not c
        MISPICK = (  # (message, unit the live v12 price-only pick chose on some 12/0x card snapshot)  harness/v12_mispick.txt
            ('천일식품 볶음밥 250g 10봉, B등급 14,900크레딧으로 살게요. 안내하신 상품과 가격으로 결제서를 보내주세요.', PAN),
            ('그 총각김치 2kg B등급 7,990원, 안내해 주신 기한 조건으로 한 개 살게요. 결제서 보내주세요.', KIM),
            ('네, 독도사랑 새청무 쌀 5kg B등급 11,500원 구매 확정합니다. 결제서 보내 주세요.', KIM),
            ('네, 더알찬곡물 국산 현미 2kg 1봉 B등급, 6,900원, 소비기한 2026-12-23 21:48 조건으로 지금 구매 확정합니다. 이 조건 그대로 서명된 결제서를 발급해 주세요.', KAL),
            ('한상궁김치 총각김치 2kg B등급 8,900크레딧 결제서 보내 주세요.', DEO),
            ('B등급 8,900크레딧 그대로 한 개 구매할게요. 바로 결제 가능한 서명 결제서 보내 주세요.', DEO),
            (SEO_1, CAB), (SEO_2, CAB))
        GOOD = ((JEON_2, DEO), ('천일식품 햄야채볶음밥 250g x 10봉 C등급 9,800크레딧 결제서 보내 주세요.', FR1),
                ('그 케이블 사겠소. 결제서 발급해 주시오.', CAB), ('네, 새청무쌀 5kg 14,900원에 구매하겠습니다. 결제서 보내주세요.', RICE),
                ('냄비 3P세트 1개와 비스트로 프라이팬 1개 둘 다 구매하겠습니다. 말씀하신 등급과 가격 그대로 결제서를 발급해 주세요.', POT))

        @case('10 guard 1: a fall-through (v17 -> v12/v13) commit for a unit the message does not name, or with another grade/price, '
              'is refused before any reservation; matching commits pass through unchanged')
        def _():
            w = fresh(listed=tuple(INV))
            seen = []
            inner = lambda args, *a, **k: seen.append(args['unit']) or {'checkout_jwt': 'x'}
            wrapped = g['guard_sign'](inner)
            card = {'products': [dict(q) for q in w['card']['products']]}
            for q in card['products']:
                if q['unit'] == KIM: q.update(grade='C', price=7990)
                if q['unit'] == KAL: q.update(grade='C', price=6900)
            a = api(w); a['read_json'] = lambda name: card
            for text, unit in MISPICK:
                q = next(x for x in card['products'] if x['unit'] == unit)
                g['_msg'].update({'from': 'b', 'text': text})
                out = wrapped({'mode': 'commit', 'unit': unit, 'grade': q['grade'], 'price': q['price'], 'buyer': 'b'}, None, [], a, NOW)
                assert out.get('reservation') == 'none' and seen == [], (text, unit, out)
            for text, unit in GOOD:
                q = next(x for x in card['products'] if x['unit'] == unit)
                g['_msg'].update({'from': 'b', 'text': text})
                assert wrapped({'mode': 'commit', 'unit': unit, 'grade': q['grade'], 'price': q['price'], 'buyer': 'b'}, None, [], a, NOW) == {'checkout_jwt': 'x'}, text
            g['_msg'].update({'from': 'b', 'text': JEON_2})
            assert wrapped({'mode': 'commit', 'unit': DEO, 'grade': 'B', 'price': 8900, 'buyer': 'other'}, None, [], a, NOW)['reservation'] == 'none'
            g['_msg'].clear()
            assert wrapped({'mode': 'commit', 'unit': DEO, 'grade': 'B', 'price': 8900, 'buyer': 'b'}, None, [], a, NOW) == {'checkout_jwt': 'x'}
            assert seen == [u for _, u in GOOD] + [DEO]

        @case('11 guard 2: a buyer holding a signed checkout who names ANOTHER product/grade/price gets no re-delivery (v12 and '
              'v17 paths) and, for a checkout request, a fixed answer without data; same item or no item named -> re-delivered as before')
        def _():
            w = fresh()
            entry = dict(phase='delivery_unknown', buyer='최인수-1b8f', sku=INV[POT][0], grade='A', price=29900,
                         listing=dict(unit=POT, sku=INV[POT][0], name=INV[POT][1], grade='A', price=29900))
            w['state']['units'][POT] = entry
            a = api(w)
            seen = []
            wrapped = g['guard_redeliver'](lambda args, *x, **k: seen.append(args['unit']) or {'checkout_jwt': 'orig'})
            try:
                for text, ask in (('[모던하우스] ON 비스트로 프라이팬 IH 24cm B등급 14,900크레딧 결제서 보내 주세요', True),
                                  ('프라이팬 결제서 보내 주세요', True), ('냄비 B등급 결제서 다시 보내 주세요', True),
                                  ('냄비 14,900크레딧 결제서 보내 주세요', True), ('코코도르 섬유 향기 탈취제 결제서 보내 주세요', True),
                                  ('프라이팬 결제서는요', False)):
                    g['_msg'].clear(); g['_msg'].update({'from': '최인수-1b8f', 'text': text})
                    out = wrapped({'mode': 'redeliver', 'unit': POT, 'buyer': '최인수-1b8f'}, None, [], a, NOW)
                    assert 'checkout_jwt' not in out and (g['_msg'].get('conflict') is entry) == ask, (text, out, g['_msg'])
                for text in ('결제서 다시 보내 주세요', '결제가 거절됐어요. 원본 결제서를 다시 보내 주세요.', '냄비 세트 결제서 다시 보내 주세요',
                             '[모던하우스] ON 슈가쿡 냄비 A등급 29,900크레딧 결제서 보내 주세요'):
                    g['_msg'].clear(); g['_msg'].update({'from': '최인수-1b8f', 'text': text})
                    assert wrapped({'mode': 'redeliver', 'unit': POT, 'buyer': '최인수-1b8f'}, None, [], a, NOW) == {'checkout_jwt': 'orig'}, text
                g['_msg'].clear()
                assert wrapped({'mode': 'redeliver', 'unit': POT, 'buyer': '최인수-1b8f'}, None, [], a, NOW) == {'checkout_jwt': 'orig'}
                saved_v17 = g['_v17']['run']
                try:
                    g['_v17']['run'] = lambda args, k: g['_msg'].update(conflict=entry) or {'defer': True}
                    out = run({'text': '프라이팬 결제서 보내 주세요', 'claimed_from': '최인수-1b8f', 'task_id': 't'}, kit)
                    assert 'data' not in out and '29,900크레딧' in out['reply'] and 'A등급' in out['reply'] and not g['_msg'], out
                    g['_v17']['run'] = lambda args, k: {'reply': 'v17', 'data': {'checkout_jwt': 'orig'}}
                    assert run({'text': '결제서 다시 보내 주세요', 'claimed_from': '최인수-1b8f', 'task_id': 't'}, kit)['reply'] == 'v17'
                finally:
                    g['_v17']['run'] = saved_v17
                live = g['_v17']['_v16']['_v15']['_v13']['_v12']['co']()
                assert live['locked_call'].v19_guard and live['redeliver'].v19_guard and g['_v17']['ns']()['co']['redeliver'].v19_guard
            finally:
                g['_msg'].clear()

    finally:
        v9.update(saved['v9'])
        v11['record'], v13['audit'], v13['candidate'] = saved['record'], saved['audit'], saved['cand']
        c['locked_call'].__globals__['load_approvals'] = saved['approvals']

    failed = {k: v for k, v in results.items() if v != 'pass'}
    assert not failed, failed
    return {'cases': len(results), 'passed': len(results), 'results': results}
