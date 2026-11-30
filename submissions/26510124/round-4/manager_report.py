"""Read-only facts for the manager's operations report. No model, market, wallet or writes.

Every number comes from files the shop already keeps. Anything that cannot be read is
reported as unknown, never as zero. The warnings are fixed rules, so the same state always
gives the same findings whether or not the model is available to word the report.
"""
import json
import math
import time
from collections import Counter
from pathlib import Path

from operations_view import clean, read, snapshot, tail

HOUR = 3600


def number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def rows(root, relative, limit_bytes=400000):
    """Tail of a small JSONL file kept under the shop root."""
    path = Path(root)/relative
    try:
        if path.is_symlink() or not path.resolve().is_relative_to(Path(root).resolve()): return []
        with path.open('rb') as stream:
            stream.seek(0, 2); start = max(0, stream.tell()-limit_bytes); stream.seek(start)
            lines = stream.read().decode('utf-8', 'replace').splitlines()[bool(start):]
    except OSError:
        return []
    result = []
    for line in lines:
        try: row = json.loads(line)
        except ValueError: continue
        if isinstance(row, dict): result.append(row)
    return result


def facts(root, owner=None, now=None, started=None, view=None):
    now = time.time() if now is None else now
    root = Path(root)
    view = snapshot(root, owner, now) if view is None else view
    result = {'at': now, 'observed_at': view.get('observed_at'), 'observation_verified': bool(view.get('fresh')),
              'uptime_minutes': round((now-started)/60) if number(started) else None}
    warnings = []
    observed = number(view.get('observed_at'))
    result['observation_age_seconds'] = round(now-observed) if observed else None

    # Money. Capital comes from the reconciled purchase history, never from a guess.
    evidence = read(root, 'state/shop/evidence.json', {}) or {}
    capital = None
    try:
        from strategy.runtime import read_evidence
        capital = ((read_evidence(root, 'shop', now) or {}).get('launch') or {}).get('capital_credits')
    except Exception:
        capital = None
    balance = view.get('balance_credits')
    held = [u for u in view.get('inventory', []) if isinstance(u, dict)]
    held_cost = sum(u['cost'] for u in held if type(u.get('cost')) is int)
    result['money'] = {'balance': balance, 'starting_capital': capital, 'held_stock_cost': held_cost,
                       'net_change_including_stock_at_cost':
                           balance+held_cost-capital if type(balance) is int and type(capital) is int else None}

    # Seller terms need a grade seen within 60 s, so the dashboard often has no price for a moment.
    # For the report, price each unit at its last observed grade; that is an estimate, not a quote.
    estimated = {}
    try:
        from strategy.runtime import read_evidence, inventory_seller_terms, policy
        current = read_evidence(root, 'shop', now) or {}
        for unit in current.get('units', [])[:64]:
            try:
                terms = inventory_seller_terms(dict(unit, grade_observed_at=now), current, policy()['shop'], now)
                estimated[unit['id']] = (terms.get('opening_price', terms.get('price_floor')), terms.get('price_floor'))
            except (KeyError, ValueError, TypeError, AttributeError): continue
    except Exception:
        estimated = {}
    result['inventory'] = [{'name': u.get('name'), 'grade': u.get('grade'), 'cost': u.get('cost'),
                            'asking_price': (u.get('pricing') or {}).get('opening_price') or estimated.get(u.get('id'), (None, None))[0],
                            'price_floor': (u.get('pricing') or {}).get('price_floor') or estimated.get(u.get('id'), (None, None))[1],
                            'held_hours': round((now-u['supplied_at'])/HOUR, 1) if number(u.get('supplied_at')) else None,
                            'hours_to_expiry': round((u['expires_at']-now)/HOUR) if number(u.get('expires_at')) else None,
                            'available': u.get('available')} for u in held]
    batch = view.get('validation_batch') or {}
    result['limits'] = {'held_units': len(held), 'max_units': batch.get('max_held_skus'),
                        'max_per_product': batch.get('max_units_per_sku'), 'buying_status': batch.get('status'),
                        'buying_reason': batch.get('reason'),
                        'spending_room': ((view.get('budget') or {}).get('sales_first') or {}).get('remaining_spend_credits')}

    # Purchases: the durable intent file. Times use the verified market-clock offset when present.
    purchases = read(root, 'state/shop/purchases.json', {}) or {}
    offset = None
    try: offset = number((evidence.get('market_clock') or {}).get('local_minus_market_seconds'))
    except AttributeError: offset = None
    if offset is None:
        raw_clock = read(root, 'state/shop/evidence_raw.json', {}, limit=40000000) or {}
        try: offset = raw_clock['restock_received_at']-raw_clock['raw']['restock']['now']
        except (KeyError, TypeError): offset = None
    bought = []; unconfirmed = []
    for key, row in purchases.items() if isinstance(purchases, dict) else []:
        if not isinstance(row, dict): continue
        if row.get('status') != 'confirmed':
            unconfirmed.append({'id': key, 'status': row.get('status'), 'sku': row.get('sku')}); continue
        unit = ((row.get('result') or {}).get('units') or [{}])[0]
        at = unit.get('supplied_at')+offset if number(unit.get('supplied_at')) and offset is not None else None
        bought.append({'name': unit.get('name', row.get('sku')), 'grade': unit.get('grade'),
                       'total': (row.get('quote_response') or {}).get('total'), 'at': at})
    recent_buys = [b for b in bought if b['at'] is not None and now-b['at'] <= 24*HOUR]
    result['purchases'] = {'total': len(bought), 'last_24h': len(recent_buys),
                           'last_3h': sum(1 for b in recent_buys if now-b['at'] <= 3*HOUR),
                           'hours_since_last': round((now-max(b['at'] for b in bought if b['at'] is not None))/HOUR, 1)
                                               if any(b['at'] is not None for b in bought) else None,
                           'recent': [dict(b, hours_ago=round((now-b['at'])/HOUR, 1)) for b in recent_buys[-6:]],
                           'unconfirmed': unconfirmed}
    if unconfirmed:
        warnings.append({'level': 'critical', 'topic': 'purchase',
                         'text': f'확정되지 않은 매입 결제 {len(unconfirmed)}건. 풀릴 때까지 모든 매입이 거절됩니다.'})

    sales = [s for s in view.get('sales', []) if isinstance(s, dict) and number(s.get('at'))]
    recent_sales = [s for s in sales if now-s['at'] <= 24*HOUR]
    profits = [s['net_profit'] for s in sales if type(s.get('net_profit')) is int]
    result['sales'] = {'total_shown': len(sales), 'last_24h': len(recent_sales),
                       'last_3h': sum(1 for s in recent_sales if now-s['at'] <= 3*HOUR),
                       'profit_last_24h': sum(s['net_profit'] for s in recent_sales if type(s.get('net_profit')) is int),
                       'profit_all_shown': sum(profits) if profits else None,
                       'hours_since_last': round((now-max(s['at'] for s in sales))/HOUR, 1) if sales else None,
                       'recent': [{'name': s.get('name'), 'price': s.get('price'), 'net_profit': s.get('net_profit'),
                                   'hours_ago': round((now-s['at'])/HOUR, 1)} for s in recent_sales[-6:]]}

    # Quotes drawn and why they were not bought (last three hours).
    flow = read(root, '.local/shop-flow.json', {}) or {}
    per_window = Counter(q.get('window') for q in flow.get('quotes', [])
                         if isinstance(q, dict) and q.get('status') != 'rate_limited' and number(q.get('at'))
                         and now-q['at'] <= HOUR)
    rotation = [r for r in rows(root, '.local/quote-rotation.jsonl') if number(r.get('at')) and now-r['at'] <= 3*HOUR]
    rejected = Counter(r.get('reason') for r in rotation if r.get('status') == 'retired_unpaid')
    result['quotes'] = {'per_window_last_hour': sorted(per_window.values()),
                        'windows_last_hour': len(per_window), 'rejected_last_3h': dict(rejected)}

    plan = view.get('plan') or {}
    plan_at = number(plan.get('at'))
    result['plan'] = {'valid': bool(plan.get('valid')), 'age_minutes': round((now-plan_at)/60) if plan_at else None,
                      'next_in_minutes': round((plan['next_at']-now)/60) if number(plan.get('next_at')) else None,
                      'targets': [{'name': t.get('name'), 'max_total': t.get('max_total_credits'),
                                   'expected_sale': (t.get('pricing') or {}).get('expected_sale_price')}
                                  for t in plan.get('targets', []) if isinstance(t, dict)],
                      'eligible_now': [t.get('sku') for t in plan.get('remaining_targets', []) if isinstance(t, dict)]}
    if not result['plan']['valid']:
        warnings.append({'level': 'warning', 'topic': 'plan', 'text': '유효한 매입 계획이 없습니다. 분석가의 다음 계획을 기다립니다.'})
    elif not result['plan']['targets']:
        warnings.append({'level': 'warning', 'topic': 'plan', 'text': '현재 매입 계획에 품목이 0개입니다.'})

    # Forum.
    journal = read(root, '.local/marketing.json', {}) or {}
    posts = [p for p in journal.get('posts', []) if isinstance(p, dict) and number(p.get('at'))]
    hour_posts = [p for p in posts if now-p['at'] <= HOUR]
    status = Counter(p.get('status') for p in hour_posts)
    last_posted = max((p['at'] for p in posts if p.get('status') == 'posted'), default=None)
    shown = [p for p in view.get('marketing', {}).get('posts', []) if isinstance(p, dict) and p.get('text')]
    result['forum'] = {'our_posts_last_hour_by_status': dict(status), 'our_replies_to_buyer_posts_last_24h': sum(1 for p in posts if p.get('thread') is not None
                           and p.get('status') == 'posted' and now-p['at'] <= 24*HOUR),
                       'minutes_since_last_post': round((now-last_posted)/60) if last_posted else None,
                       'latest_text': shown[-1]['text'][:300] if shown else None}
    sellable = [u for u in held if u.get('available') is True]
    if sellable and (last_posted is None or now-last_posted > 20*60):
        warnings.append({'level': 'warning', 'topic': 'forum',
                         'text': '팔 수 있는 재고가 있는데 20분 넘게 홍보글이 올라가지 않았습니다.'})
    if status.get('rate_limited', 0) >= 3:
        warnings.append({'level': 'warning', 'topic': 'forum',
                         'text': f"최근 1시간 포럼 게시가 {status['rate_limited']}번 거절(429)됐습니다."})

    # Customers.
    # The dashboard shows only the last twenty inquiries; count from the inbox file.
    inbox = read(root, '.local/demand-inbox.json', None, limit=4000000)
    inbox = inbox if isinstance(inbox, list) else view.get('inquiries', [])
    inquiries = [r for r in inbox if isinstance(r, dict) and number(r.get('at')) and now-r['at'] <= 3*HOUR]
    # The dashboard keeps only the last few replies; count from the activity log itself.
    activity = [r for r in rows(root, 'logs/react.jsonl', 4000000)
                if r.get('role') == 'shop' and number(r.get('ts')) and now-r['ts'] <= 3*HOUR]
    replies = [{'at': r['ts'], 'text': (r.get('args') or {}).get('text')} for r in activity if r.get('action') == 'reply']
    checkouts = [r for r in activity if r.get('action') == 'shop_checkout']
    no_stock = [r for r in replies if isinstance(r.get('text'), str) and '재고가 없' in r['text']]
    result['customers'] = {'inquiries_last_3h': len(inquiries), 'replies_last_3h': len(replies),
                           'checkouts_issued_last_3h': len(checkouts),
                           'no_stock_replies_last_3h': len(no_stock),
                           'recent_inquiries': [str(r.get('text'))[:160] for r in inquiries[-5:]]}

    # Roles and the observation the rest depends on.
    result['roles'] = [{'role': r.get('role'), 'connected': r.get('connected'),
                        'health': (r.get('health') or {}).get('state') if isinstance(r.get('health'), dict) else None,
                        'pending': r.get('pending')} for r in view.get('roles', []) if isinstance(r, dict)]
    for role in result['roles']:
        if owner is not None and role['role'] != 'debugger' and role['connected'] is not True:
            warnings.append({'level': 'critical', 'topic': 'service', 'text': f"{role['role']} 역할이 연결돼 있지 않습니다."})
        if role['health'] not in (None, 'ok'):
            warnings.append({'level': 'warning', 'topic': 'model', 'text': f"{role['role']} 역할의 모델 상태: {role['health']}"})
    if observed is None:
        warnings.append({'level': 'critical', 'topic': 'observation', 'text': '시장 관측 기록이 없습니다.'})
    elif now-observed > 15*60:
        warnings.append({'level': 'critical', 'topic': 'observation',
                         'text': f'마지막 시장 관측이 {round((now-observed)/60)}분 전입니다. 그동안 매입·판매가 보류됩니다.'})
    if batch.get('enabled') and batch.get('status') == 'acquiring' and bought:
        idle = result['purchases']['hours_since_last']
        if idle is not None and idle >= 3:
            reasons = ', '.join(f'{k} {v}건' for k, v in rejected.most_common(3)) or '견적 기록 없음'
            warnings.append({'level': 'warning', 'topic': 'purchase',
                             'text': f'빈 자리가 있는데 {idle}시간째 매입이 없습니다. 최근 3시간 거절 사유: {reasons}.'})
    for unit in result['inventory']:
        if unit['hours_to_expiry'] is not None and unit['hours_to_expiry'] <= 24:
            warnings.append({'level': 'warning', 'topic': 'stock',
                             'text': f"{unit['name']} 소비기한이 {unit['hours_to_expiry']}시간 남았습니다."})
        elif unit['held_hours'] is not None and unit['held_hours'] >= 24:
            warnings.append({'level': 'warning', 'topic': 'stock',
                             'text': f"{unit['name']} {unit['held_hours']}시간째 미판매입니다."})
    if result['customers']['replies_last_3h'] >= 3 and len(no_stock) == result['customers']['replies_last_3h']:
        warnings.append({'level': 'info', 'topic': 'customers',
                         'text': f'최근 3시간 손님 응대 {len(no_stock)}건이 모두 "재고 없음"이었습니다.'})
    if result['uptime_minutes'] is not None and result['uptime_minutes'] < 10:
        warnings.append({'level': 'info', 'topic': 'service',
                         'text': f"서비스가 {result['uptime_minutes']}분 전에 재시작됐습니다. 일부 수치는 아직 안정되지 않았을 수 있습니다."})
    result['warnings'] = warnings
    return clean(result)


def won(value):
    return f'{value:,}' if type(value) is int else '확인 불가'


def render(data):
    """A complete short report without any model, used when the model cannot answer."""
    stamp = time.strftime('%m.%d %H:%M', time.localtime(data['at']))
    money = data['money']; buys = data['purchases']; sales = data['sales']
    level = ('문제 있음' if any(w['level'] == 'critical' for w in data['warnings'])
             else '확인 필요' if any(w['level'] == 'warning' for w in data['warnings']) else '정상')
    lines = [f'운영 보고 · {stamp} · {level}', '',
             f"지갑 {won(money['balance'])} · 보유 재고 원가 {won(money['held_stock_cost'])} · "
             f"시작 대비 {won(money['net_change_including_stock_at_cost'])}",
             f"매입 최근 3시간 {buys['last_3h']}건 / 24시간 {buys['last_24h']}건 · "
             f"판매 최근 3시간 {sales['last_3h']}건 / 24시간 {sales['last_24h']}건 (24시간 손익 {won(sales['profit_last_24h'])})",
             f"보유 {data['limits']['held_units']}/{data['limits']['max_units'] or '?'}개"]
    for unit in data['inventory'][:10]:
        lines.append(f"- {unit['name']} {unit['grade'] or '?'} · 원가 {won(unit['cost'])} · 판매가 {won(unit['asking_price'])} · "
                     f"{unit['held_hours'] if unit['held_hours'] is not None else '?'}시간 보유")
    quotes = data['quotes']
    lines.append(f"견적 최근 1시간 창 {quotes['windows_last_hour']}개, 창당 {quotes['per_window_last_hour'] or '기록 없음'}")
    plan = data['plan']
    lines.append('계획 ' + (', '.join(str(t['name'])[:14] for t in plan['targets']) or '없음')
                 + (f" (작성 {plan['age_minutes']}분 전)" if plan['age_minutes'] is not None else ''))
    forum = data['forum']
    lines.append(f"홍보 최근 1시간 {forum['our_posts_last_hour_by_status'] or '없음'} · 마지막 게시 "
                 f"{forum['minutes_since_last_post'] if forum['minutes_since_last_post'] is not None else '?'}분 전")
    lines.append('')
    if data['warnings']:
        lines.append('확인할 점')
        lines += [f"- {w['text']}" for w in data['warnings']]
    else:
        lines.append('규칙 점검에서 걸린 항목이 없습니다.')
    if not data['observation_verified']:
        lines.append('참고: 지금 관측이 회계 대조 전이라 재고·손익은 마지막 저장 기록 기준입니다.')
    return '\n'.join(lines)
