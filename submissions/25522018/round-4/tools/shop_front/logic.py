"""Deterministic buyer-facing Round 4 A2A shop handler.

Only issue checkout for exactly one authenticated, owned item; never spend or
move shop funds. Settlement is forwarded only with bound mandates and the
market is the final authority. Existing reservations are never overwritten.
"""
import base64
import datetime
import hashlib
import json
import re
import sqlite3
import time
import uuid

import httpx

DB = 'sale_reservations.sqlite'
SKU_RE = re.compile(r'\bG[0-9a-fA-F]{8}\b', re.I)
PURCHASE_RE = re.compile(r'(?i)\b(?:buy|purchase|checkout|pay|order)\b|구매|결제|주문|살게|사겠')
MIN_PRICE = 214


def reply(text, data=None, state='input_required'):
    out = {'reply': text, 'state': state}
    if data is not None:
        out['data'] = data
    return out


def integer(n, minimum=0):
    return type(n) is int and n >= minimum


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def get_official(kit, path):
    r = httpx.get(kit.market + path,
                  headers={'Authorization': 'Bearer ' + kit.token('shop')} if path == '/api/inventory' else {},
                  timeout=8)
    r.raise_for_status()
    return r.json()


def owned_units(kit):
    x = get_official(kit, '/api/inventory')
    units = x.get('units') if isinstance(x, dict) else None
    if not isinstance(units, list) or not all(isinstance(u, dict) and
        isinstance(u.get('sku'), str) and isinstance(u.get('unit'), str)
        and u['unit'] for u in units):
        raise ValueError('Inventory could not be verified.')
    if len({u['unit'] for u in units}) != len(units):
        raise ValueError('Duplicate inventory IDs.')
    return units


def catalog(kit):
    raw = get_official(kit, '/api/catalog')
    items = raw if isinstance(raw, list) else raw.get('catalog', raw.get('items')) if isinstance(raw, dict) else None
    if not isinstance(items, list) or not all(isinstance(i, dict) and
       isinstance(i.get('sku'), str) and isinstance(i.get('name'), str) and
       integer(i.get('list_price'), MIN_PRICE) for i in items):
        raise ValueError('Catalog is not verifiable.')
    return items


def conn():
    db = sqlite3.connect(DB, timeout=8, isolation_level=None)
    db.execute('PRAGMA busy_timeout=8000')
    db.execute('CREATE TABLE IF NOT EXISTS reservations (unit TEXT PRIMARY KEY, sku TEXT NOT NULL, price INTEGER NOT NULL, state TEXT NOT NULL, jwt TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS settlement_attempts (unit TEXT PRIMARY KEY, order_id TEXT UNIQUE NOT NULL, body_hash TEXT NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL, result TEXT)')
    return db


def present(u):
    exp = u.get('expires_at')
    if exp is None:
        return u.get('kind') == 'goods'
    try:
        t = float(exp) if type(exp) in (int, float) else datetime.datetime.fromisoformat(exp.replace('Z', '+00:00')).timestamp()
        return t > time.time() + 3600
    except (ValueError, TypeError, OverflowError, AttributeError):
        return False


def validated_settlement(body, checkout, unit, sku, price, shop_url):
    try:
        if not isinstance(body, dict) or set(body) != {'order', 'checkout_jwt', 'checkout_mandate', 'payment_mandate'}:
            return False
        if body['checkout_jwt'] != checkout:
            return False
        parts = checkout.split('.')
        if len(parts) != 3 or not all(parts):
            return False
        p = json.loads(base64.urlsafe_b64decode(parts[1] + '=' * (-len(parts[1]) % 4)))
        if p.get('unit') != unit or p.get('item') != sku or p.get('price') != price or p.get('currency') != 'credits' or p.get('shop_url') != shop_url:
            return False
        order = body['order']
        oid = order['id']
        if not isinstance(oid, str) or not oid:
            return False
        cm = body['checkout_mandate']
        pm = body['payment_mandate']
        if not all(isinstance(m, dict) and isinstance(m.get('mandate'), dict) and isinstance(m.get('sig'), str) and m['sig'] for m in (cm, pm)):
            return False
        oc = order['mandates']['checkout']['mandate']
        op = order['mandates']['payment']['mandate']
        h = base64.urlsafe_b64encode(hashlib.sha256(checkout.encode()).digest()).decode().rstrip('=')
        c = cm['mandate']
        q = pm['mandate']
        if not (c.get('vct') == 'mandate.checkout.1' and c.get('order') == oid and
                c.get('open_mandate') == hashlib.sha256(canon(oc)).hexdigest() and
                c.get('checkout_jwt') == checkout and c.get('checkout_hash') == h):
            return False
        if not (q.get('vct') == 'mandate.payment.1' and q.get('order') == oid and
                q.get('open_mandate') == hashlib.sha256(canon(op)).hexdigest() and
                q.get('payee') == shop_url and integer(q.get('amount'), MIN_PRICE) and q['amount'] == price and
                q.get('currency') == 'credits' and q.get('checkout_hash') == h):
            return False
        valid_hash = lambda x: isinstance(x, str) and bool(re.fullmatch(r'0x[a-fA-F0-9]{64}', x))
        return valid_hash(q.get('tx_hash')) and valid_hash(q.get('fee_tx_hash')) and q['tx_hash'].lower() != q['fee_tx_hash'].lower()
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        return False


def settle(body, kit):
    if not isinstance(body, dict) or not isinstance(body.get('checkout_jwt'), str):
        return reply('Please provide the original signed checkout and payment mandates.')
    db = None
    try:
        db = conn()
        db.execute('BEGIN IMMEDIATE')
        matches = db.execute("SELECT unit,sku,price FROM reservations WHERE jwt=? AND state='issued'", (body['checkout_jwt'],)).fetchall()
        if len(matches) != 1 or not validated_settlement(body, body['checkout_jwt'], *matches[0], kit.shop_url):
            db.execute('ROLLBACK')
            return reply('Settlement rejected: checkout or payment mandates do not match.', state='rejected')
        unit, sku, price = matches[0]
        oid = body['order']['id']
        raw = canon(body).decode('utf-8')
        digest = hashlib.sha256(raw.encode()).hexdigest()
        db.execute('INSERT INTO settlement_attempts VALUES (?,?,?,?,?,NULL)', (unit, oid, digest, raw, 'pending'))
        if db.execute("UPDATE reservations SET state='settling' WHERE unit=? AND state='issued'", (unit,)).rowcount != 1:
            raise ValueError('reservation changed')
        db.execute('COMMIT')
        # From here onward never replay a settlement automatically if outcome is unknown.
        r = httpx.post(kit.market + '/api/settle', json=body,
                       headers={'Authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        try:
            result = r.json()
        except ValueError:
            result = None
        if r.status_code != 200 or not isinstance(result, dict) or result.get('settled') is not True:
            return reply('Settlement is not confirmed. Unit locked pending manual reconciliation.', {'status': r.status_code, 'body_hash': digest}, 'rejected')
        db.execute('BEGIN IMMEDIATE')
        db.execute("UPDATE settlement_attempts SET state='confirmed', result=? WHERE unit=? AND state='pending'", (json.dumps(result, ensure_ascii=False), unit))
        db.execute("UPDATE reservations SET state='settled' WHERE unit=? AND state='settling'", (unit,))
        db.execute('COMMIT')
        return reply('Payment and delivery settled by the official market.', {'settled': True, 'result': result}, 'completed')
    except Exception:
        if db is not None:
            try: db.execute('ROLLBACK')
            except sqlite3.Error: pass
        return reply('Settlement outcome is uncertain. Manual reconciliation required; no automatic retry.', state='rejected')
    finally:
        if db is not None: db.close()


def run(args, kit):
    if not isinstance(args, dict):
        return reply('Invalid message data.')
    text = args.get('text', '')
    d = args.get('data') if isinstance(args.get('data'), dict) else {}
    if isinstance(d.get('body'), dict) and 'checkout_jwt' in d['body']:
        return settle(d['body'], kit)
    if set(('order', 'checkout_jwt', 'checkout_mandate', 'payment_mandate')).issubset(d):
        return settle(d, kit)
    if not isinstance(text, str):
        return reply('Please provide a product name or SKU.')
    qty = d.get('quantity', d.get('qty', 1))
    if not integer(qty, 1) or qty != 1:
        return reply('Please request exactly one unit per checkout.')
    candidate = d.get('sku', d.get('product'))
    if not isinstance(candidate, str):
        m = SKU_RE.search(text)
        candidate = m.group(0) if m else None
    explicit = bool(PURCHASE_RE.search(text)) or d.get('action') in ('checkout', 'buy', 'purchase')
    try:
        items = catalog(kit)
        units = owned_units(kit)
        if candidate:
            matches = [i for i in items if i['sku'].lower() == candidate.lower() or i['name'].lower() == candidate.lower()]
        else:
            matches = [i for i in items if i['name'].lower() in text.lower()]
        if len(matches) != 1:
            return reply('Please provide an exact product SKU for an inventory or checkout request.')
        item = matches[0]
        available = [u for u in units if u.get('sku') == item['sku'] and present(u)]
        if not available:
            return reply('This item is not currently owned or available; no checkout can be issued.', {'sku': item['sku'], 'available_units': 0})
        price = item['list_price']
        if not explicit:
            return reply('In stock. Ask to buy this SKU to receive a signed checkout.', {'sku': item['sku'], 'name': item['name'], 'price': price, 'currency': 'credits', 'available_units': len(available)})
        db = conn()
        try:
            db.execute('BEGIN IMMEDIATE')
            previously = {r[0] for r in db.execute('SELECT unit FROM reservations').fetchall()}
            selectable = [u for u in available if u['unit'] not in previously]
            if not selectable:
                db.execute('ROLLBACK')
                return reply('All units are reserved or awaiting reconciliation.', {'sku': item['sku'], 'available_units': 0})
            u = selectable[0]
            db.execute('INSERT INTO reservations VALUES (?,?,?,?,NULL)', (u['unit'], u['sku'], price, 'pending'))
            db.execute('COMMIT')
            payload = {'id': str(uuid.uuid4()), 'shop': kit.name, 'shop_url': kit.shop_url,
                       'item': u['sku'], 'price': price, 'task': str(uuid.uuid4()),
                       'currency': 'credits', 'iat': int(time.time()), 'unit': u['unit']}
            if u.get('cert') is not None:
                payload['cert'] = u['cert']
            signed = kit.sign_jwt(payload, 'shop')
            if not isinstance(signed, str) or not signed:
                raise ValueError('signing failed')
            db.execute('BEGIN IMMEDIATE')
            count = db.execute("UPDATE reservations SET state='issued',jwt=? WHERE unit=? AND state='pending'", (signed, u['unit'])).rowcount
            if count != 1:
                raise ValueError('reservation changed')
            db.execute('COMMIT')
            return reply('Signed checkout issued. Buyer must pay and return signed payment mandates for settlement.',
                         {'checkout_jwt': signed, 'sku': u['sku'], 'unit': u['unit'], 'price': price, 'currency': 'credits'}, 'completed')
        finally:
            db.close()
    except Exception:
        return reply('Marketplace, inventory, or signing verification failed. No checkout issued.', state='rejected')
