import json, re, time, base64, uuid
import email.utils
from urllib.parse import urlparse
import httpx

SKU_RE = re.compile(r'^G[0-9a-fA-F]{8}$')


def b64url_json(s):
    s = str(s)
    s += '=' * (-len(s) % 4)
    return json.loads(base64.urlsafe_b64decode(s.encode()).decode('utf-8'))


def decode_jwt(tok):
    try:
        parts = str(tok).split('.')
        if len(parts) != 3:
            return None, 'jwt not 3 parts'
        p = b64url_json(parts[1])
        if not isinstance(p, dict):
            return None, 'jwt payload not object'
        return p, None
    except Exception as ex:
        return None, 'jwt decode: ' + str(ex)[:120]


def check_payload(p, now):
    flags = []
    if not (isinstance(p.get('item'), str) and SKU_RE.match(p['item'])):
        flags.append('item_not_sku')
    if type(p.get('price')) is not int:
        flags.append('price_not_int')
    if not (isinstance(p.get('task'), str) and p['task'].strip()):
        flags.append('task_bad')
    iat = p.get('iat')
    if now is not None:
        if not isinstance(iat, (int, float)) or isinstance(iat, bool) or abs(iat - now) > 600:
            flags.append('iat_skew')
    if p.get('unit') in (None, ''):
        flags.append('unit_missing')
    if p.get('claim') not in ('A', 'B', 'C'):
        flags.append('claim_bad')
    w = p.get('warranty_hours')
    if type(w) is not int or not (0 <= w <= 72):
        flags.append('warranty_bad')
    return flags


def find_jwt(obj, depth=0):
    if depth > 6:
        return None
    if isinstance(obj, dict):
        v = obj.get('checkout_jwt')
        if isinstance(v, str) and v.count('.') == 2:
            return v
        for x in obj.values():
            r = find_jwt(x, depth + 1)
            if r:
                return r
    elif isinstance(obj, list):
        for x in obj:
            r = find_jwt(x, depth + 1)
            if r:
                return r
    return None


def collect(result):
    texts, datas, state = [], [], None
    if not isinstance(result, dict):
        return '', [], None
    st = result.get('status')
    if isinstance(st, dict):
        state = st.get('state')
        m = st.get('message')
        if isinstance(m, dict):
            for pt in m.get('parts') or []:
                if isinstance(pt, dict):
                    if isinstance(pt.get('text'), str):
                        texts.append(pt['text'])
                    if 'data' in pt:
                        datas.append(pt['data'])
    for pt in result.get('parts') or []:
        if isinstance(pt, dict):
            if isinstance(pt.get('text'), str):
                texts.append(pt['text'])
            if 'data' in pt:
                datas.append(pt['data'])
    for a in result.get('artifacts') or []:
        if isinstance(a, dict):
            for pt in a.get('parts') or []:
                if isinstance(pt, dict):
                    if isinstance(pt.get('text'), str):
                        texts.append(pt['text'])
                    if 'data' in pt:
                        datas.append(pt['data'])
    return '\n'.join(texts), datas, state


def market_now(market, errors):
    try:
        r = httpx.get(market.rstrip('/') + '/api/restock', timeout=5)
        try:
            b = r.json()
            n = b.get('now') if isinstance(b, dict) else None
            if isinstance(n, (int, float)) and not isinstance(n, bool):
                return n / 1000.0 if n > 1e12 else float(n)
        except Exception:
            pass
        d = r.headers.get('date') if hasattr(r, 'headers') else None
        if d:
            return email.utils.parsedate_to_datetime(d).timestamp()
    except Exception as ex:
        errors.append('market time: ' + str(ex)[:120])
    errors.append('market time unknown')
    return None


def run(args, kit):
    out = {'ok': False, 'card_ok': False, 'endpoint': None, 'status': None, 'latency_ms': None,
           'reply': '', 'state': None, 'data': [], 'jwt': None, 'flags': [], 'errors': []}
    errors = out['errors']
    try:
        base = str(getattr(kit, 'shop_url', '') or '').rstrip('/')
        if not base:
            errors.append('kit.shop_url empty')
            out['flags'].append('no_answer')
            return out
        endpoint = base
        try:
            r = httpx.get(base + '/.well-known/agent-card.json', timeout=8)
            if r.status_code == 200:
                card = r.json()
                out['card_ok'] = isinstance(card, dict)
                u = card.get('url') if isinstance(card, dict) else None
                if isinstance(u, str) and u.startswith('http') and urlparse(u).netloc == urlparse(base).netloc:
                    endpoint = u
            else:
                errors.append('card status %s' % r.status_code)
        except Exception as ex:
            errors.append('card: ' + str(ex)[:120])
        out['endpoint'] = endpoint
        msg = {'jsonrpc': '2.0', 'id': 'cc', 'method': 'message/send',
               'params': {'message': {'role': 'user', 'messageId': 'cc-' + uuid.uuid4().hex[:12],
                                      'parts': [{'kind': 'text', 'text': '라면 있어요?'}]}}}
        t0 = time.perf_counter()
        body = None
        try:
            p = httpx.post(endpoint, json=msg, headers={'content-type': 'application/json'}, timeout=10)
            out['latency_ms'] = int((time.perf_counter() - t0) * 1000)
            out['status'] = p.status_code
            if p.status_code != 200:
                errors.append('a2a status %s: %s' % (p.status_code, (p.text or '')[:100]))
            try:
                body = p.json()
            except Exception:
                errors.append('a2a reply not json')
        except Exception as ex:
            out['latency_ms'] = int((time.perf_counter() - t0) * 1000)
            errors.append('a2a post: ' + str(ex)[:120])
        if isinstance(body, dict) and isinstance(body.get('error'), dict):
            errors.append('jsonrpc error: ' + str(body['error'])[:160])
        result = body.get('result') if isinstance(body, dict) else None
        text, datas, state = collect(result)
        out['reply'], out['data'], out['state'] = text, datas, state
        if not text and not datas:
            out['flags'].append('no_answer')
        if out['latency_ms'] is not None and out['latency_ms'] > 1000:
            out['flags'].append('latency_over_1s')
        tok = find_jwt(datas) or find_jwt(result)
        if tok:
            payload, err = decode_jwt(tok)
            if err:
                errors.append(err)
                out['flags'].append('jwt_undecodable')
            else:
                now = market_now(kit.market, errors)
                out['jwt'] = payload
                out['flags'].extend(check_payload(payload, now))
        out['ok'] = out['status'] == 200 and 'no_answer' not in out['flags']
    except Exception as ex:
        errors.append('unexpected: ' + str(ex)[:160])
    return out
