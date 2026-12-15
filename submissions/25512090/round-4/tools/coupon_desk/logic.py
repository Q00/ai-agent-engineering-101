import json, os, time, secrets

CP = 'coupons.json'
CH = 'customer_history.json'

def _load(path):
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    return {}

def _save(data):
    with open('coupons.json.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace('coupons.json.tmp', CP)

def run(args, kit):
    action = args.get('action', 'issue')
    data = _load(CP)
    now = int(time.time())
    if action == 'issue':
        buyer = args.get('buyer')
        if not buyer:
            return {'error': 'buyer required'}
        hist = _load(CH).get(buyer, [])
        if not hist:
            return {'error': 'no ledger-verified purchase history for this buyer'}
        discount = int(args.get('discount', 500))
        exp = now + 7 * 86400
        code = 'CP-' + secrets.token_hex(4).upper()
        payload = {'id': code, 'shop': kit.name, 'buyer': buyer, 'discount': discount, 'exp': exp, 'iat': now, 'task': 'coupon'}
        token = kit.sign_jwt(payload, 'shop')
        data[code] = {'buyer': buyer, 'discount': discount, 'expires': exp, 'issued_at': now, 'coupon_jwt': token, 'status': 'issued'}
        _save(data)
        return {'code': code, 'discount': discount, 'expires': exp, 'coupon_jwt': token, 'buyer': buyer}
    if action == 'redeem':
        code = args.get('code')
        rec = data.get(code) if code else None
        if not rec:
            return {'error': 'unknown code'}
        if rec.get('status') != 'issued':
            return {'error': 'coupon already used'}
        if now > int(rec.get('expires', 0)):
            return {'error': 'coupon expired'}
        if args.get('buyer') != rec.get('buyer'):
            return {'error': 'coupon not issued to this buyer'}
        if args.get('coupon_jwt') != rec.get('coupon_jwt'):
            return {'error': 'coupon signature mismatch'}
        price = int(args.get('price', 0))
        discounted = max(price - int(rec['discount']), 0)
        rec.update(status='redeemed', redeemed_at=now, redeemed_price=price, final_price=discounted)
        _save(data)
        return {'ok': True, 'price': price, 'discounted': discounted, 'code': code}
    return {'error': 'unknown action'}
