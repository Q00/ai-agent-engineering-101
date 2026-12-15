import httpx, time, json

def _fetch(kit, sku, qty):
    try:
        r = httpx.post(kit.market.rstrip('/')+'/api/supply',
                       headers={'authorization': 'Bearer '+kit.token('shop')},
                       json={'sku': sku, 'qty': qty}, timeout=15)
    except Exception as e:
        return 0, {'transport_error': str(e)[:200]}
    try:
        b = r.json()
    except Exception:
        b = {'raw': r.text[:500]}
    return r.status_code, b

def _pick(body):
    if not isinstance(body, dict):
        return None
    if isinstance(body.get('units'), list) and body.get('quote'):
        return body
    for k in ('body', 'result', 'quote_data', 'data'):
        v = body.get(k)
        if isinstance(v, dict) and isinstance(v.get('units'), list):
            return v
    return None

def run(args, kit):
    sku = str(args.get('sku') or '')
    grade = args.get('grade')
    sale = int(args.get('sale_price') or 0)
    profit = int(args.get('min_profit', 500))
    hours = float(args.get('min_shelf_hours', 24))
    qty = int(args.get('qty') or 1)
    execute = bool(args.get('execute', True)) and not bool(args.get('dry_run'))
    if not sku or grade not in ('A', 'B', 'C') or sale <= 0 or qty < 1:
        return {'ok': False, 'reason': 'invalid_args'}
    now = time.time()
    if args.get('_quote_override'):
        q = args['_quote_override']; status = 200
    else:
        status, body = _fetch(kit, sku, qty)
        q = _pick(body)
        if not q:
            return {'ok': False, 'reason': 'no_quote', 'status': status, 'body': body}
    units = q.get('units') or []
    total = int(q.get('total') or 0)
    pay = q.get('pay') or {}
    if len(units) != qty:
        return {'ok': False, 'reason': 'unit_count_mismatch', 'units': len(units), 'want': qty, 'total': total}
    u = units[0]
    expiry = u.get('expires_at')
    supplied = float(u.get('supplied_at') or 0)
    cap = sale - sale // 100 - 210 - profit
    if u.get('sku') != sku or u.get('grade') != grade:
        return {'ok': False, 'reason': 'unit_mismatch', 'unit': u, 'total': total}
    if total <= 0 or total > cap:
        return {'ok': False, 'reason': 'price_too_high', 'total': total, 'cap': cap, 'sale': sale}
    if expiry is not None and float(expiry) - now < hours * 3600:
        return {'ok': False, 'reason': 'shelf_too_short', 'remaining_h': round((float(expiry)-now)/3600, 2), 'need_h': hours}
    if not (0 <= now - supplied <= 600):
        return {'ok': False, 'reason': 'quote_too_old', 'age_s': round(now-supplied, 1)}
    if not all(k in pay for k in ('to', 'wei', 'data')) or int(pay.get('wei') or 0) != total * 10**15:
        return {'ok': False, 'reason': 'bad_pay_terms', 'pay': {k: pay.get(k) for k in ('to', 'wei')}}
    plan = {'ok': True, 'sku': sku, 'grade': grade, 'total': total, 'cap': cap, 'unit': u.get('unit'), 'remaining_h': None if expiry is None else round((float(expiry)-now)/3600, 2)}
    if not execute:
        plan['dry_run'] = True
        return plan
    # 중복 결제 방지: 결제 전 로그에 시도 기록, 성공 제출 후 완료 표시
    tx = kit.pay(pay['to'], str(pay['wei']), pay['data'], role='shop')
    h = tx[0] if isinstance(tx, (tuple, list)) else tx
    r = httpx.post(kit.market.rstrip('/')+'/api/supply',
                   headers={'authorization': 'Bearer '+kit.token('shop')},
                   json={'quote': q['quote'], 'tx_hash': h}, timeout=15)
    try:
        sb = r.json()
    except Exception:
        sb = r.text[:300]
    ok = r.status_code < 400
    rec = dict(plan); rec.update({'tx_hash': h, 'submit_status': r.status_code, 'submit': sb, 'ts': int(now)})
    try:
        rec['ok'] = ok
        with open('data/purchase_log.json', 'a') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass
    if not ok:
        return {'ok': False, 'reason': 'submit_failed_no_retry', 'tx_hash': h, 'status': r.status_code, 'body': sb, 'total': total}
    return rec
