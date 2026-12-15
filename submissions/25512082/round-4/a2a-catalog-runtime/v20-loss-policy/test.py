"""egg_catalog_reply v20 test: the whole v19 suite first (-> v17 -> ... checkout v10), then (A) the loss policy in BOTH
private checkout v10 copies and (B) the settled-item + new-item request. Generated test wallet, in-memory
journal/card/vault/inbox; no network, no file writes, no shop key. Each case is reported as pass or its cause."""
import hashlib
import json
import threading
import traceback
from pathlib import Path
from runpy import run_path
from sys import path

NOW = 1_796_820_373
H = 3600
LEGACY = {'u-63d02a05e023': ('G2b27288a', 'B', 5897, 5490, 671), 'u-9d491f8f79ba': ('G029aaaaa', 'C', 10785, 10990, 114),
          'u-66b2ba910464': ('G0eggaaaa', 'C', 6412, 6290, 394)}        # unit: sku, grade, cost, approved price, max_loss (v10 test)
POT, PAN, KLX = 'u-a7ff6f5b0544', 'u-65be2521e8fd', 'u-65a6453b5ee9'
POT_NAME, PAN_NAME = '[모던하우스] ON 슈가쿡 세라믹코팅 인덕션겸용 편수 냄비 3P세트 14 16 20CM', '[모던하우스] ON 비스트로 프라이팬 IH 24cm'
LEE = ('냄비 세트 결제서는 이미 buy로 결제 완료했어요. 시장 결제 기록상 29,900크레딧 결제됐습니다. 열린 결제서를 갱신해 주시고, '
       '프라이팬 IH 24cm B등급 14,900크레딧 결제서를 보내 주세요.')


def real_loss(price, cost):
    return -(price - price // 100 - 210 - cost - 205)


def price_for(cost, loss):
    """Smallest card price whose REAL loss (fee + gas) is exactly `loss` for this cost."""
    return next(p for p in range(1, 10 * cost) if real_loss(p, cost) == loss)


def test(run, kit):
    g = run.__globals__
    v19 = g['_v19']
    results = {}

    def case(name):
        def deco(fn):
            try:
                fn()
                results[name] = 'pass'
            except Exception as exc:
                results[name] = f'FAIL: {type(exc).__name__}: {exc}'[:400] + ' @ ' + traceback.format_exc().splitlines()[-3].strip()[:120]
            return fn
        return deco

    @case('regression: egg_catalog_reply v19 suite on the v19 run (-> v17 -> v16 ... checkout v10), before v20 installs')
    def _():
        out = run_path('a2a-catalog-runtime/v19-exact-checkout/test.py')['test'](v19['run'], kit)
        assert out['passed'] == out['cases'], out

    path.insert(0, str(Path('runtime/v5.2').resolve()))
    from maroo import Wallet
    from market_kit import jwt_payload, jwt_sign
    wallet = Wallet.generate()
    g['install']()
    p = v19['chain']()
    v13, v12, v11 = p['v13'], p['v12'], p['v11']
    private = v12['co']()
    chained = v19['_v17']['_v16']['_v15']['_v13']['_v12']['co']()
    G = {'private': private['load_approvals'].__globals__, 'v17 chain': chained['load_approvals'].__globals__}
    saved = {n: {k: g10[k] for k in ('load_approvals',)} for n, g10 in G.items()}
    saved_v9 = {n: {k: g10['_v9'][k] for k in ('guarded', 'vault_rows', 'vault_append', 'read_rows')} for n, g10 in G.items()}
    saved_misc = {'record': v11['record'], 'audit': v13['audit'], 'cand': v13['candidate']}
    tlock = threading.Lock()

    def _locked(fn):
        with tlock:
            return fn()

    # ---------- in-memory market: certified rows, card, journal, vault ----------
    def world(rows, card_price, state_units=None, events=None):
        w = dict(state=dict(version=1, units=dict(state_units or {}), dirty={}, alerts={}, events=dict(events or {})),
                 signs=[], vault=[], inbox=[], audit=[], lock=threading.Lock(), rows=rows,
                 card={'products': [dict(unit=r['unit'], sku=r['sku'], name=r.get('name', r['sku']), grade=r['grade'],
                                         price=card_price[r['unit']], quantity=0 if r['unit'] in (state_units or {}) else 1)
                                    for r in rows if r['unit'] in card_price]})
        return w

    def api(w):
        class Lock:
            def __enter__(self): w['lock'].acquire()
            def __exit__(self, *a): w['lock'].release()

        def listing(unit, sku, grade, pr, allow_reserved=False):
            rs = [q for q in w['card']['products'] if q['unit'] == unit and q['sku'] == sku and q['grade'] == grade and q['price'] == pr]
            if len(rs) != 1 or rs[0]['quantity'] not in ((0, 1) if allow_reserved else (1,)):
                raise ValueError('public price or stock mismatch')
            return rs[0]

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

    def setup(g10, w):
        v9 = g10['_v9']
        v9['guarded'] = _locked
        v9['vault_rows'] = lambda: list(w['vault'])
        v9['vault_append'] = w['vault'].append
        v9['read_rows'] = lambda p_, *a: []

    quote = lambda b, pr, t: {'ts': t - 120, 'from': b, 'reply': f'1개 {pr:,}크레딧입니다.'}
    said = lambda b, pr, t: {'ts': t - 20, 'from': b, 'text': f'{pr:,}크레딧 구매 확정합니다. 결제서 보내 주세요. 바로 결제하겠습니다.',
                             'task': 'T1', 'context': 'C1'}

    def commit(g10, w, unit, pr, approvals, t=NOW, buyer='b', sku=None, ns_call=None):
        """One commit through checkout v10's locked_call of that copy (the same call v12/v13/v19 make)."""
        setup(g10, w)
        r = next(x for x in w['rows'] if x['unit'] == unit)
        args = dict(unit=unit, sku=sku or r['sku'], grade=r['grade'], price=pr, buyer=buyer)
        call = ns_call or g10['locked_call']
        try:
            return call(args, Kit(w), w['rows'], api(w), t, talk=[quote(buyer, pr, t)], inbox=[said(buyer, pr, t)], approvals=approvals)
        except ValueError as exc:
            return {'error': str(exc)}

    def entry(r, pr, max_loss, t=NOW, **kw):
        e = dict(unit=r['unit'], sku=r['sku'], price=pr, max_loss=max_loss, approved_at=t - H, expires_at=t - H + 48 * H,
                 approved_by='user 12/09 손실판매 정책 승인')
        e.update(kw)
        return e

    table = lambda *es: {e['unit']: e for e in es}
    unit_row = lambda u, cost, exp, sku='Gnew00001', grade='B': dict(unit=u, sku=sku, grade=grade, cost=cost, cert='c-' + u, expires_at=exp)

    def signed(w, out, unit, pr):
        return ('checkout_jwt' in out and w['signs'] == [unit] and jwt_payload(out['checkout_jwt'], wallet.address)['price'] == pr
                and w['state']['units'][unit]['phase'] == 'delivery_unknown')

    def refused(w, out):
        return 'checkout_jwt' not in out and w['signs'] == [] and w['vault'] == [] and not any(
            e.get('phase') in ('held', 'issuing', 'delivery_unknown') for e in w['state']['units'].values() if e.get('buyer') == 'b')

    TIERS = (  # (why, expires_at, % of cost or None = never)
        ('non-food (no expires_at)', None, 12),
        ('food, 24 h + 1 s to cutoff', NOW + H + 24 * H + 1, 0), ('food, exactly 24 h', NOW + H + 24 * H, 5),
        ('food, 12 h + 1 s', NOW + H + 12 * H + 1, 5), ('food, exactly 12 h', NOW + H + 12 * H, 10),
        ('food, 6 h + 1 s', NOW + H + 6 * H + 1, 10), ('food, exactly 6 h', NOW + H + 6 * H, 20),
        ('food, 3 h + 1 s', NOW + H + 3 * H + 1, 20), ('food, exactly 3 h', NOW + H + 3 * H, 30),
        ('food, 1 s to cutoff', NOW + H + 1, 30), ('food, at cutoff', NOW + H, None), ('food, expired', NOW - 10, None))
    COST = 10_000

    try:
        @case('A0 install: both private checkout v10 copies (v19 fast path, v17 chain) carry the policy, separately; idempotent; '
              'the live tools/checkout_offer copy (fresh module) is untouched')
        def _():
            a, b = G['private'], G['v17 chain']
            assert a is not b and a['_v20'] and b['_v20'], 'not patched'
            assert a['exception_for'].__code__.co_filename.endswith('v20-loss-policy/logic.py')
            assert b['exception_for'].__code__.co_filename.endswith('v20-loss-policy/logic.py')
            assert private['exception_for'] is a['exception_for'] and chained['exception_for'] is b['exception_for']
            before = (a['exception_for'], b['exception_for'])
            g['install']()
            assert (a['exception_for'], b['exception_for']) == before
            fresh10 = run_path('checkout-offer-runtime/v10-loss-exception/logic.py')
            assert fresh10['exception_for'].__code__.co_filename.endswith('v10-loss-exception/logic.py') and '_v20' not in fresh10

        @case('A1 policy_cap: tier edges (24/12/6/3 h, cutoff, expired), floor of %, non-food 12 %')
        def _():
            for why, exp, pct in TIERS:
                want = None if pct is None else COST * pct // 100
                got = g['policy_cap'](dict(cost=COST, expires_at=exp), NOW)
                assert got == want, (why, got, want)
            assert g['policy_cap'](dict(cost=999, expires_at=None), NOW) == 119          # floor(119.88)
            assert g['policy_cap'](dict(cost=999, expires_at=NOW + H + 2 * H), NOW) == 299

        for name, g10 in G.items():
            @case(f'A2 [{name}] each tier: price whose REAL loss (fee+gas) == cap signs once; certified cost +1 '
                  '(one credit over) refused; >24 h / past cutoff / expired never sign at a loss')
            def _(g10=g10, name=name):
                for i, (why, exp, pct) in enumerate(TIERS):
                    u = f'u-tier{i:07d}'
                    if pct:
                        cap = COST * pct // 100
                        pr = price_for(COST, cap)
                        r = unit_row(u, COST, exp)
                        w = world([r], {u: pr})
                        out = commit(g10, w, u, pr, table(entry(r, pr, 999_999)))
                        assert signed(w, out, u, pr), (name, why, out)
                        assert out['net_before_storage'] == pr - pr // 100 - 210 - COST and out['loss_exception']['max_loss'] == cap - 205, out
                        again = commit(g10, w, u, pr, table(entry(r, pr, 999_999)), buyer='c')        # one signature per unit
                        assert 'checkout_jwt' not in again and w['signs'] == [u], again
                        r2 = unit_row(u, COST + 1, exp)                       # same price, one credit more cost: loss = cap + 1
                        assert g['policy_cap'](r2, NOW) == cap and real_loss(pr, COST + 1) == cap + 1
                        w = world([r2], {u: pr})
                        out = commit(g10, w, u, pr, table(entry(r2, pr, 999_999)))
                        assert refused(w, out) and 'profit below minimum' in out['error'], (name, why, out)
                    else:
                        pr = price_for(COST, 206)                             # a 1-credit REAL loss beyond gas
                        r = unit_row(u, COST, exp)
                        w = world([r], {u: pr})
                        out = commit(g10, w, u, pr, table(entry(r, pr, 999_999)))
                        assert refused(w, out), (name, why, out)
                        assert ('cutoff' in out['error']) if pct is None else ('profit below minimum' in out['error']), (why, out)

        for name, g10 in G.items():
            @case(f'A3 [{name}] entry.max_loss (internal, gas excluded) below the policy cap binds: == internal loss signs, -1 refused')
            def _(g10=g10, name=name):
                r = unit_row('u-maxloss0001', COST, None)
                pr = price_for(COST, 1000)                                     # real 1000 <= 12 % (1200); internal loss 795
                for ml, ok in ((795, True), (794, False)):
                    w = world([r], {r['unit']: pr})
                    out = commit(g10, w, r['unit'], pr, table(entry(r, pr, ml)))
                    assert signed(w, out, r['unit'], pr) if ok else refused(w, out), (ml, out)

        for name, g10 in G.items():
            @case(f'A4 [{name}] refused: no entry, wrong price, wrong sku, entry for another unit, card price != entry, '
                  'uncertified unit, expired / not yet valid / expiring now, reserved unit, other buyer after sign')
            def _(g10=g10, name=name):
                r = unit_row('u-fail00000001', COST, None)
                o = unit_row('u-fail00000002', COST, None)
                pr = price_for(COST, 900)
                good = entry(r, pr, 5000)
                cases = [
                    ('no entry', [r, o], {r['unit']: pr}, {}, r['unit'], pr, None),
                    ('entry price differs (card and request at another loss price)', [r, o], {r['unit']: pr - 10}, table(good), r['unit'], pr - 10, None),
                    ('entry sku differs', [r, o], {r['unit']: pr}, table(dict(good, sku='Gother000')), r['unit'], pr, None),
                    ('request sku differs from entry', [r, o], {r['unit']: pr}, table(good), r['unit'], pr, 'Gother000'),
                    ('entry for another unit of same sku', [r, o], {o['unit']: pr}, table(good), o['unit'], pr, None),
                    ('card shows another price', [r, o], {r['unit']: pr + 100}, table(good), r['unit'], pr, None),
                    ('expired', [r], {r['unit']: pr}, table(entry(r, pr, 5000, approved_at=NOW - 49 * H, expires_at=NOW - H)), r['unit'], pr, None),
                    ('expires exactly now', [r], {r['unit']: pr}, table(entry(r, pr, 5000, approved_at=NOW - H, expires_at=NOW)), r['unit'], pr, None),
                    ('approved in the future', [r], {r['unit']: pr}, table(entry(r, pr, 5000, approved_at=NOW + 10, expires_at=NOW + H)), r['unit'], pr, None),
                ]
                for why, rows, card, ap, u, p_, sku in cases:
                    w = world(rows, card)
                    out = commit(g10, w, u, p_, ap, sku=sku)
                    assert refused(w, out), (name, why, out)
                w = world([o], {r['unit']: pr, o['unit']: pr}); w['card']['products'].append(dict(unit=r['unit'], sku=r['sku'], grade='B', price=pr, quantity=1))
                out = commit(g10, w, o['unit'], pr, table(good))              # entry unit not in certified inventory
                assert refused(w, out), out
                w = world([r], {r['unit']: pr}, state_units={r['unit']: dict(phase='delivery_unknown', buyer='x', price=pr, sku=r['sku'], grade='B')})
                assert refused(w, commit(g10, w, r['unit'], pr, table(good)))
                w = world([r], {r['unit']: pr})
                assert signed(w, commit(g10, w, r['unit'], pr, table(good)), r['unit'], pr)
                out = commit(g10, w, r['unit'], pr, table(good), buyer='c', t=NOW + 5)
                assert 'checkout_jwt' not in out and w['signs'] == [r['unit']], out

        for name, g10 in G.items():
            @case(f'A5 [{name}] approvals file: absent / malformed (each v10 rule kept, legacy max_loss cap 1000, validity 7 d) '
                  '-> fail closed with the reason, through the real file loader path')
            def _(g10=g10, name=name):
                r = unit_row('u-file00000001', COST, None)
                pr = price_for(COST, 900)
                good = entry(r, pr, 5000)
                legacy = entry(dict(unit='u-63d02a05e023', sku='G2b27288a'), 5490, 671)
                bad_docs = [[], {'version': 1}, {'version': 2, 'approvals': []}, {'version': 1, 'approvals': [{'unit': r['unit']}]},
                            {'version': 1, 'approvals': [dict(good, max_loss='5000')]}, {'version': 1, 'approvals': [dict(good, extra=1)]},
                            {'version': 1, 'approvals': [good, good]}, {'version': 1, 'approvals': [dict(good, max_loss=0)]},
                            {'version': 1, 'approvals': [dict(good, max_loss=-5)]}, {'version': 1, 'approvals': [dict(good, price=0)]},
                            {'version': 1, 'approvals': [dict(good, expires_at=good['approved_at'] + 7 * 86400 + 1)]},
                            {'version': 1, 'approvals': [dict(good, expires_at=good['approved_at'])]},
                            {'version': 1, 'approvals': [dict(good, approved_by=' ')]},
                            {'version': 1, 'approvals': [dict(legacy, max_loss=1001)]}]
                for doc in bad_docs:
                    try:
                        g10['parse_approvals'](json.dumps(doc))
                        raise AssertionError(('accepted', doc))
                    except ValueError:
                        pass
                for text in ('{not json', ''):
                    try:
                        g10['parse_approvals'](text); raise AssertionError(text)
                    except ValueError:
                        pass
                ok = {'version': 1, 'approvals': [good, dict(good, unit='u-file00000009', expires_at=good['approved_at'] + 7 * 86400), legacy]}
                assert set(g10['parse_approvals'](json.dumps(ok))) == {r['unit'], 'u-file00000009', 'u-63d02a05e023'}
                original = (private if name == 'private' else chained)['load_approvals']     # v10's own loader (the v15 test
                assert original.__code__.co_filename.endswith('v10-loss-exception/logic.py')  # leaves a stub in the v17 copy)
                assert original('no-such-loss-sale-approvals.json') == {}
                real = g10['load_approvals']
                try:
                    for doc, ok_ in ((None, False), ([], False), (dict(ok, version=2), False), (ok, True)):
                        g10['load_approvals'] = (lambda path=None: {}) if doc is None else (lambda path=None, d=doc: g10['parse_approvals'](json.dumps(d)))
                        w = world([r], {r['unit']: pr})
                        out = commit(g10, w, r['unit'], pr, None)          # approvals=None: the loader path the live call uses
                        if ok_:
                            assert signed(w, out, r['unit'], pr), out
                        else:
                            assert refused(w, out) and 'profit below minimum' in out['error'], (doc, out)
                            assert doc is None or 'approvals ignored' in out.get('note', ''), out
                finally:
                    g10['load_approvals'] = real

        @case('A6 legacy 3 units and every non-loss sale: same outcome as a fresh, unpatched checkout v10 (payload equal except '
              'the random id/task; net, reservation, loss_exception, errors equal), on both copies')
        def _():
            fresh10 = run_path('checkout-offer-runtime/v10-loss-exception/logic.py')
            rows = [unit_row(u, c, NOW + 2 * H if u == 'u-66b2ba910464' else NOW + 900_000, sku=s, grade=gr) for u, (s, gr, c, _, _) in LEGACY.items()]
            rows += [unit_row('u-normal000001', 8000, None, sku='Gnorm0001'), unit_row('u-normal000002', 8000, NOW + 2 * H, sku='Gnorm0002'),
                     unit_row('u-normal000003', 8000, NOW + 20 * H, sku='Gnorm0003')]
            legacy_ok = table(*(entry(dict(unit=u, sku=s), pr, ml, approved_at=NOW - H, expires_at=NOW + 47 * H) for u, (s, _, _, pr, ml) in LEGACY.items()))
            reqs = [(u, pr, legacy_ok) for u, (_, _, _, pr, _) in LEGACY.items()]                     # legacy at their approved loss
            reqs += [(u, pr, table(dict(legacy_ok[u], max_loss=ml - 1))) for u, (_, _, _, pr, ml) in LEGACY.items()]   # 1 short
            reqs += [(u, pr + 100, legacy_ok) for u, (_, _, _, pr, _) in LEGACY.items()]             # other price
            reqs += [(u, pr, {}) for u, (_, _, _, pr, _) in LEGACY.items()]                          # no file
            for u in ('u-normal000001', 'u-normal000002', 'u-normal000003'):
                reqs += [(u, 9900, {}), (u, 9900, legacy_ok), (u, 8500, {}), (u, 8500, legacy_ok), (u, 8200, {})]   # profit / loss, no entry
            for name, g10 in G.items():
                for u, pr, ap in reqs:
                    outs = []
                    for ns in (fresh10, g10):
                        w = world(rows, {x['unit']: pr for x in rows})
                        out = commit(ns, w, u, pr, ap)
                        tok = out.pop('checkout_jwt', None)
                        pl = jwt_payload(tok, wallet.address) if tok else None
                        if pl:
                            pl = {k: v for k, v in pl.items() if k not in ('id', 'task')}
                        outs.append((out, pl, w['signs'], {k: {kk: vv for kk, vv in v.items() if kk != 'digest'} for k, v in w['state']['units'].items()}))
                    assert outs[0] == outs[1], (name, u, pr, outs)

        # ---------- fast path end to end with the loss policy (v19's own chain) ----------
        def fast_world(rows, card, state_units=None, events=None):
            w = world(rows, card, state_units, events)
            for q in w['card']['products']:
                q['name'] = next(x for x in rows if x['unit'] == q['unit']).get('name', q['sku'])
            return w

        def msg(w, buyer, text, t=NOW, approvals=None, talk=()):
            setup(G['private'], w)
            v11['record'] = w['inbox'].append
            v13['audit'] = w['audit'].append
            G['private']['load_approvals'] = lambda path=None: dict(approvals or {})
            args = {'text': text, 'claimed_from': buyer, 'task_id': 'T9', 'context_id': 'C9', 'data': None}
            return args, Kit(w), dict(now=t + 0.5, api=api(w), units=w['rows'], talk=list(talk))

        KLX_ROW = dict(unit_row(KLX, 13082, None, sku='Ge7c7a1f6', grade='C'), name='크리넥스 3겹 데코&소프트 와이드 35mX24롤')
        KLX_TEXT = '크리넥스 3겹 데코&소프트 와이드 35mX24롤 C등급 {p:,}크레딧 결제서 보내 주세요.'

        @case('A7 fast path (exact single-item request): non-food unit at a policy loss price with an entry signs once; '
              'one credit over the 12 % cap, no entry, or entry for another price -> no signature, no reservation')
        def _():
            cap = 13082 * 12 // 100                                   # 1569
            pr = price_for(13082, cap)
            for ap, cost, ok in ((table(entry(KLX_ROW, pr, 9999)), 13082, True), (table(entry(KLX_ROW, pr, 9999)), 13083, False),
                                 ({}, 13082, False), (table(entry(KLX_ROW, pr + 10, 9999)), 13082, False)):
                r = dict(KLX_ROW, cost=cost)
                w = fast_world([r], {KLX: pr})
                a, k, kw = msg(w, '구매자-1', KLX_TEXT.format(p=pr), approvals=ap)
                out = v19['fast'](a, k, **kw)
                if ok:
                    assert out and out.get('data') and w['signs'] == [KLX], out
                    assert jwt_payload(out['data']['checkout_jwt'], wallet.address)['price'] == pr
                else:
                    assert not (out and out.get('data')) and w['signs'] == [] and w['state']['units'] == {}, (cost, ap, out)

        # ---------- B: settled first item + new item ----------
        POT_ROW = dict(unit_row(POT, 24144, None, sku='G46040dc6', grade='A'), name=POT_NAME)
        PAN_ROW = dict(unit_row(PAN, 10554, None, sku='Gb09cd76b', grade='B'), name=PAN_NAME)
        KLX_ROW2 = dict(KLX_ROW)

        def settle(buyer='이연정-a55f', amount=29900, phase='settle', ev_buyer=None, kind='settle', unit=POT):
            su = {POT: dict(phase=phase, buyer=buyer, sku='G46040dc6', grade='A', price=29900, route='normal')}
            ev = {POT: {'kind': kind, 'data': dict(buyer=ev_buyer or buyer, unit=unit, amount=amount, sku='G46040dc6', name=POT_NAME, grade='A')}}
            return su, ev

        def lee(text=LEE, su_ev=None, listed=(PAN,), t=NOW, klx=14900):
            su, ev = su_ev or settle()
            rows = [POT_ROW, PAN_ROW, KLX_ROW2]
            w = fast_world(rows, {POT: 29900, PAN: 14900, KLX: klx}, su, ev)
            for q in w['card']['products']:
                if q['unit'] not in listed:
                    q['quantity'] = 0
            a, k, kw = msg(w, '이연정-a55f', text, t=t)
            a['claimed_from'] = '이연정-a55f'
            return w, g['mixed'](a, k, **kw)

        @case('B1 이연정 21:47: settled pot (journal settle + settle event, same buyer/unit/amount) is excluded -> pan B 14,900 '
              'signed once through v19; pot not re-signed; inbox keeps the original text + the confirmed view')
        def _():
            w, out = lee()
            assert out and out['state'] == 'completed' and w['signs'] == [PAN], out
            assert jwt_payload(out['data']['checkout_jwt'], wallet.address)['price'] == 14900
            assert w['state']['units'][POT]['phase'] == 'settle' and w['state']['units'][PAN]['buyer'] == '이연정-a55f'
            assert len(w['inbox']) == 1 and w['inbox'][0]['text'] == LEE and '29,900' not in w['inbox'][0]['confirmation_view'], w['inbox']
            assert w['vault'][0]['unit'] == PAN and len(w['vault']) == 1
            # the same message again: she now holds the pan checkout -> no new signature
            a, k, kw = msg(w, '이연정-a55f', LEE, t=NOW + 20)
            assert g['mixed'](a, k, **kw) is None and w['signs'] == [PAN]

        @case('B2 negatives -> None (v19 decides as today, nothing signed): pot not settled, settled by another buyer, event of '
              'another buyer/unit/amount/kind, other amount stated, paid sentence also names the pan, pot asked again, two new '
              'items, no payment report, pan reserved, view without the pot name')
        def _():
            bad = [
                ('not settled (delivery_unknown)', LEE, settle(phase='delivery_unknown')),
                ('not settled (held)', LEE, settle(phase='held')),
                ("another buyer's settle", LEE, settle(buyer='이전아-7bf5')),
                ('event buyer differs', LEE, settle(ev_buyer='이전아-7bf5')),
                ('event amount differs', LEE, settle(amount=29000)),
                ('event unit differs', LEE, settle(unit=PAN)),
                ('event kind not settle', LEE, settle(kind='expire')),
                ('different amount stated', LEE.replace('29,900', '29,000'), None),
                ('amount stated is the pan price', LEE.replace('29,900', '14,900'), None),
                ('paid sentence names the pan too', LEE.replace('시장 결제 기록상', '프라이팬도 시장 결제 기록상'), None),
                ('pot requested again', LEE.replace('프라이팬 IH 24cm B등급 14,900크레딧', '냄비 세트 A등급 29,900크레딧'), None),
                ('two new items', LEE.replace('결제서를 보내 주세요.', '결제서와 크리넥스 3겹 C등급 14,900크레딧 결제서를 보내 주세요.'), None),
                ('no payment report', '냄비 세트 29,900크레딧은 됐고, 프라이팬 IH 24cm B등급 14,900크레딧 결제서를 보내 주세요.', None),
                ('paid sentence without the pot name', LEE.replace('냄비 세트 결제서는 이미', '이미'), None),
                ('one sentence (no split)', '냄비 29,900크레딧 결제 완료했고 프라이팬 IH 24cm B등급 14,900크레딧 결제서 보내 주세요.', None),
            ]
            for why, text, se in bad:
                w, out = lee(text, se)
                assert out is None and w['signs'] == [] and w['inbox'] == [] and PAN not in w['state']['units'], (why, out, w['signs'])
            for ph in ('expire', 'released', 'sent', None):           # journal not 'settle' (even with a settle event)
                su, ev = settle()
                su[POT]['phase'] = ph
                w, out = lee(su_ev=(su, ev))
                assert out is None and w['signs'] == [], (ph, out)
                assert g['settled']('이연정-a55f', w['state']) == [] and g['paid_view'](LEE, '이연정-a55f', w['state'], w['card']) is None
            # the view itself may not name the settled amount again (checked before v19 sees it)
            w, _ = lee(listed=())
            assert g['paid_view'](LEE.replace('보내 주세요.', '보내 주세요, 29,900크레딧 말고요.'), '이연정-a55f', w['state'], w['card']) is None
            assert '29,900' not in g['paid_view'](LEE, '이연정-a55f', w['state'], w['card'])
            # two new items after the exclusion: v19 answers 'one item per message' without data -> mixed gives None, records nothing
            two = LEE.replace('결제서를 보내 주세요.', '결제서와 크리넥스 3겹 데코&소프트 와이드 35mX24롤 C등급 13,900크레딧 결제서를 보내 주세요.')
            w, out = lee(two, listed=(PAN, KLX), klx=13900)
            assert out is None and w['signs'] == [] and w['inbox'] == [], out
            w, out = lee(listed=())                                   # pan already reserved/sold
            assert out is None and w['signs'] == [], out
            # and v19's own fast path on the original text still signs nothing (as today)
            w = fast_world([POT_ROW, PAN_ROW], {POT: 29900, PAN: 14900}, *settle())
            a, k, kw = msg(w, '이연정-a55f', LEE)
            out = v19['fast'](a, k, **kw)
            assert not (out and out.get('data')) and w['signs'] == [], out

        @case('B3 run(): installs the policy, a signed mixed answer is returned, anything else goes to v19.run unchanged; '
              'preflight and an install failure never reach mixed')
        def _():
            calls = []
            saved_run, saved_mixed, saved_install = v19['run'], g['mixed'], g['install']
            try:
                v19['run'] = lambda a, k: calls.append(a) or {'v19': True}
                g['mixed'] = lambda a, k: {'reply': 'm', 'data': {'checkout_jwt': 'x'}}
                assert run({'text': LEE, 'claimed_from': 'x'}, kit) == {'reply': 'm', 'data': {'checkout_jwt': 'x'}} and calls == []
                g['mixed'] = lambda a, k: None
                assert run({'text': LEE, 'claimed_from': 'x'}, kit) == {'v19': True} and calls[-1]['text'] == LEE
                g['mixed'] = lambda a, k: (_ for _ in ()).throw(OSError('journal'))
                assert run({'text': LEE, 'claimed_from': 'x'}, kit) == {'v19': True}
                g['mixed'] = lambda a, k: (_ for _ in ()).throw(AssertionError('preflight must not reach mixed'))
                assert run({'mode': 'preflight'}, kit) == {'v19': True}
                g['install'] = lambda: (_ for _ in ()).throw(ValueError('digest'))
                assert run({'text': LEE, 'claimed_from': 'x'}, kit) == {'defer': True}
            finally:
                v19['run'], g['mixed'], g['install'] = saved_run, saved_mixed, saved_install

    finally:
        for n, g10 in G.items():
            g10.update(saved[n])
            g10['_v9'].update(saved_v9[n])
        v11['record'], v13['audit'], v13['candidate'] = saved_misc['record'], saved_misc['audit'], saved_misc['cand']

    failed = {k: v for k, v in results.items() if v != 'pass'}
    assert not failed, failed
    return {'cases': len(results), 'passed': len(results), 'results': results}
