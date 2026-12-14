"""checkout (결제서·예약): turns picks into quotes. The line a customer reads (name, certified grade, shelf life, price),
the 5-minute reservation and the append-only books, and the signed checkout: one an answer, short, so that a
customer's kit pays it by the shop's name alone.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx

_M_checkout = True
globals().setdefault('TESTING', [False])               # set by shopagent.run(): a test must not leave records that look like customers


def _need(*mods):
    """Other tools this one builds on, read from tools/<name>/logic.py into this namespace (once)."""
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('pricing')
def line_text(name, grade, hours, price, note=''):
    """Step 3. The one fixed form of a quote line."""
    rem = '남은 기한 정보 없음' if hours is None else f'남은 기한 {hours}시간(약 {hours / 24:.1f}일)'
    return f'{name} · 시장 인증 {grade}등급 · {rem} · {int(price):,}크레딧 · 결제서 드립니다{note}'


def quote(c):
    """Step 2 of an answer. For each pick: the price (promo, haggle, regular, event), a 5-minute reservation and the books;
    one signed checkout for the first pick. c is the answer's dict; sets c['options'], c['body'], c['any_event']."""
    picks, lines, kit, args, now, dry = c['picks'], c['lines'], c['kit'], c['args'], c['now'], c['dry']
    promo, settled, nth, pct, rpct, epct, ename = c['promo'], c['settled'], c['nth'], c['pct'], c['rpct'], c['epct'], c['ename']
    options, body, any_event = [], [], []
    with (io.StringIO() if dry else open('data/book.jsonl', 'a', encoding='utf-8')) as f:
        for k, (ln, u) in enumerate(picks):
            price, first = u['price'], (k == 0)
            if promo and first: price = promo_price(price, u['floor'], settled)
            cut = price < u['price']                     # a unit already at its floor gets no discount: do not say it did
            if pct: price = haggle_price(price, u['floor'], pct)
            if rpct and not u.get('clear'):
                was, price = price, max(u['floor'], int(price * (1 - rpct / 100)))
            ecut = False
            if epct and not u.get('clear'):
                before, price = price, max(u['floor'], int(price * (1 - epct / 100)))
                ecut = price < before
            q = f'q{now}{u["unit"][-6:]}'                # short ids keep the checkout short: customers who copy a long one break its signature
            f.write(json.dumps({'type': 'quote', 'ts': now, 'quote_id': q, 'sku': ln['sku'], 'unit': u['unit'], 'price': price,
                                'expires_at': now + 300, 'ref': u['ref'], 'promo': bool(promo and first and cut), 'nth': nth,
                                'haggle_pct': pct, 'from': args.get('claimed_from'), 'task': args.get('task_id')},
                               ensure_ascii=False) + '\n')
            f.write(json.dumps({'type': 'reservation', 'quote_id': q, 'unit': u['unit'], 'reserved_until': now + 300},
                               ensure_ascii=False) + '\n')
            if u['hold']:
                f.write(json.dumps({'type': 'price_hold', 'sku': ln['sku'], 'unit': u['unit'], 'grade': ln['grade'],
                                    'ref': u['ref'], 'price': price, 'ts': now}, ensure_ascii=False) + '\n')
            # One checkout an answer (11-25 19:20): all 5 'signature rejected' complaints after the short checkout came
            # after answers that carried 2 or 3 checkouts (5 of 25), none after 103 answers with one. A customer who must
            # choose one copies it, and a copied one breaks. The other picks are held for this customer and get their
            # checkout when asked for by name.
            jwt = None if k else 'DRY-RUN' if dry else kit.sign_jwt(
                {'id': q, 'shop': '아마-ZONE', 'shop_url': kit.shop_url, 'item': ln['sku'], 'price': int(price), 'task': q,
                 'currency': 'credits', 'iat': now, 'unit': u['unit'], 'claim': ln['grade'], 'warranty_hours': warranty(u)}, 'shop')
            # the unit's certificate is not put inside the checkout (it made it 860 characters long; three customers on
            # 11-25 had "not signed by this shop" after copying it). It goes next to it, in the data.
            options.append({'checkout_jwt': jwt, 'quote_id': q, 'item': ln['sku'], 'name': ln['name'], 'unit': u['unit'],
                            'price': int(price), 'claim': ln['grade'], 'hours_left': u['hours'], 'expires_at': now + 300,
                            'promo': bool(promo and first and cut), 'warranty_hours': warranty(u),
                            'grade_note': '등급은 결제서(claim)에 적혀 있고 시장이 정산할 때 확인해 기록합니다.'})
            note = ''
            if ln['grade'] == 'C': note += ' (A·B등급은 지금 없어 C등급으로 안내드립니다. 기한이 짧습니다)' if not any(
                x['sku'] == ln['sku'] and x['grade'] in ('A', 'B') for x in lines) else ' (C등급: 기한이 짧은 대신 쌉니다)'
            if u.get('clear'): note += ' (기한 임박 떨이: 오늘 드실 분께 원가 아래로 드립니다)'
            if promo and first and cut: note += ' · 오픈 기념 10% 할인 적용'
            if pct: note += f' · 흥정 {pct:g}% 적용'
            if rpct and not u.get('clear') and price < was: note += f' · 단골 {rpct}% 할인 적용'
            if ecut: note += f' · {ename} 특가 {epct}% 적용'; any_event.append(1)
            line = line_text(ln['name'], ln['grade'], u['hours'], price, f' · 지금 재고 {len(ln["units"])}개' + note)
            body.append('- ' + (line if not k else line.replace(' · 결제서 드립니다', ' · 5분간 잡아 두었습니다')))
        if pct and picks:
            f.write(json.dumps({'type': 'haggle', 'task': args.get('task_id'), 'pct': pct, 'ts': now}, ensure_ascii=False) + '\n')
    c['options'], c['body'], c['any_event'] = options, body, any_event

def run(args, kit):
    """{name, grade, hours, price} -> the quote line exactly as a customer would read it."""
    try: return {'ok': True, 'line': line_text(str(args['name']), str(args['grade']), args.get('hours'), int(args['price']))}
    except (KeyError, ValueError, TypeError): return {'ok': False, 'error': 'name, grade, price are required'}
