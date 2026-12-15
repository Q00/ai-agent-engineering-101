import json, re, time, uuid, base64
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
import httpx

CARD_URL = 'https://private-hills-surely-poet.trycloudflare.com/.well-known/agent-card.json'
QUESTION = '\ub77c\uba74 \uc788\uc5b4\uc694?'
SKU_RE = re.compile(r'^G[0-9a-f]{8}$')
JWT_RE = re.compile(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')


def decode_jwt(tok):
    try:
        mid = tok.split('.')[1]
        mid += '=' * (-len(mid) % 4)
        return json.loads(base64.urlsafe_b64decode(mid.encode()).decode('utf-8'))
    except Exception:
        return None


def find_endpoint(card):
    if not isinstance(card, dict):
        return None
    for k in ('url', 'endpoint'):
        v = card.get(k)
        if isinstance(v, str) and v.startswith('http'):
            return v
    for k in ('additionalInterfaces', 'interfaces'):
        lst = card.get(k)
        if isinstance(lst, list):
            for it in lst:
                if isinstance(it, dict) and isinstance(it.get('url'), str):
                    return it['url']
    return None


def parse_result(body):
    out = {'state': None, 'reply': '', 'data': []}
    if not isinstance(body, dict):
        return out
    res = body.get('result')
    if not isinstance(res, dict):
        return out
    texts = []
    def eat(parts):
        if not isinstance(parts, list):
            return
        for p in parts:
            if not isinstance(p, dict):
                continue
            kind = p.get('kind') or p.get('type')
            if kind == 'text' and isinstance(p.get('text'), str):
                texts.append(p['text'])
            elif kind == 'data':
                out['data'].append(p.get('data'))
    st = res.get('status')
    if isinstance(st, dict):
        out['state'] = st.get('state')
        msg = st.get('message')
        if isinstance(msg, dict):
            eat(msg.get('parts'))
    if out['state'] is None:
        out['state'] = res.get('state')
    eat(res.get('parts'))
    for a in res.get('artifacts') or []:
        if isinstance(a, dict):
            eat(a.get('parts'))
    out['reply'] = '\n'.join(texts)
    return out


def find_jwt(data, text):
    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == 'checkout_jwt' and isinstance(v, str):
                    return v
                r = walk(v)
                if r:
                    return r
        elif isinstance(x, list):
            for v in x:
                r = walk(v)
                if r:
                    return r
        return None
    j = walk(data)
    if j:
        return j
    m = JWT_RE.search(text or '')
    return m.group(0) if m and decode_jwt(m.group(0)) else None


def check_payload(p, now):
    flags = []
    if not isinstance(p, dict):
        return ['jwt_undecodable']
    if not (isinstance(p.get('item'), str) and SKU_RE.match(p['item'])):
        flags.append('item_not_sku')
    pr = p.get('price')
    if not (isinstance(pr, int) and not isinstance(pr, bool)):
        flags.append('price_not_int')
    if not (isinstance(p.get('task'), str) and p['task']):
        flags.append('task_bad')
    iat = p.get('iat')
    if now is None:
        flags.append('iat_unchecked_no_market_time')
    elif not (isinstance(iat, (int, float)) and not isinstance(iat, bool) and abs(iat - now) <= 600):
        flags.append('iat_off')
    if not (isinstance(p.get('unit'), str) and p['unit']):
        flags.append('unit_missing')
    if 'claim' in p and p.get('claim') not in ('A', 'B', 'C'):
        flags.append('claim_bad')
    if 'warranty_hours' in p:
        w = p.get('warranty_hours')
        if not (isinstance(w, int) and not isinstance(w, bool) and 0 <= w <= 72):
            flags.append('warranty_bad')
    return flags


def market_now(client, market, errors):
    try:
        r = client.get(market.rstrip('/') + '/api/restock', timeout=5)
        try:
            n = r.json().get('now')
            if isinstance(n, (int, float)):
                return n
        except Exception:
            pass
        d = r.headers.get('date')
        if d:
            return int(parsedate_to_datetime(d).timestamp())
    except Exception as e:
        errors.append('market_now: %s' % e)
    return None


def run(args, kit):
    out = {'ok': False, 'card_ok': False, 'endpoint': None, 'status': None, 'latency_ms': None,
           'reply': '', 'state': None, 'data': [], 'jwt': None, 'flags': [], 'errors': []}
    errors, flags = out['errors'], out['flags']
    try:
        if getattr(kit, 'testing', False):
            return _fake(out)
        market = getattr(kit, 'market', None) or 'https://market.ourolabs.ai'
        with httpx.Client(follow_redirects=True) as c:
            card = None
            try:
                r = c.get(CARD_URL, timeout=10)
                if r.status_code == 200:
                    card = r.json()
                    out['card_ok'] = isinstance(card, dict)
                else:
                    errors.append('card status %s' % r.status_code)
            except Exception as e:
                errors.append('card: %s' % e)
            ep = find_endpoint(card)
            if not ep:
                u = urlparse(CARD_URL)
                ep = '%s://%s/a2a' % (u.scheme, u.netloc)
                errors.append('no endpoint in card; guessed ' + ep)
            out['endpoint'] = ep
            body = {'jsonrpc': '2.0', 'id': 'card_check', 'method': 'message/send',
                    'params': {'message': {'role': 'user', 'messageId': str(uuid.uuid4()),
                                           'parts': [{'kind': 'text', 'text': QUESTION}]}}}
            t0 = time.monotonic()
            resp = None
            try:
                resp = c.post(ep, json=body, headers={'content-type': 'application/json'}, timeout=15)
            except Exception as e:
                errors.append('post: %s' % e)
            out['latency_ms'] = int((time.monotonic() - t0) * 1000)
            if resp is None:
                flags.append('no_answer')
                return out
            out['status'] = resp.status_code
            if resp.status_code != 200:
                flags.append('no_answer')
                errors.append('a2a status %s: %s' % (resp.status_code, resp.text[:200]))
            try:
                rb = resp.json()
            except Exception:
                rb = None
                errors.append('a2a reply not json')
            if isinstance(rb, dict) and rb.get('error'):
                errors.append('jsonrpc error: %s' % json.dumps(rb['error'], ensure_ascii=False)[:200])
            pr = parse_result(rb)
            out.update(state=pr['state'], reply=pr['reply'], data=pr['data'])
            if out['latency_ms'] > 1000:
                flags.append('latency_over_1s')
            tok = find_jwt(pr['data'], pr['reply'])
            if tok:
                p = decode_jwt(tok)
                out['jwt'] = p
                flags.extend(check_payload(p, market_now(c, market, errors)))
            out['ok'] = out['status'] == 200 and pr['state'] is not None
    except Exception as e:
        errors.append('unexpected: %s' % e)
    return out


def _b64(o):
    return base64.urlsafe_b64encode(json.dumps(o, separators=(',', ':')).encode()).decode().rstrip('=')


def _fake(out):
    now = 1795524912
    payload = {'item': 'G0213a185', 'task': 'card_check-fake', 'price': 1500, 'unit': 'u1',
               'currency': 'credits', 'iat': now}
    tok = _b64({'alg': 'EIP191', 'typ': 'JWT'}) + '.' + _b64(payload) + '.sig'
    body = {'jsonrpc': '2.0', 'id': 'card_check', 'result': {'status': {'state': 'input-required',
            'message': {'parts': [{'kind': 'text', 'text': 'fake'}, {'kind': 'data', 'data': {'checkout_jwt': tok}}]}}}}
    pr = parse_result(body)
    out.update(ok=True, card_ok=True, endpoint='fake', status=200, latency_ms=1,
               state=pr['state'], reply=pr['reply'], data=pr['data'])
    tok2 = find_jwt(pr['data'], pr['reply'])
    out['jwt'] = decode_jwt(tok2)
    out['flags'].extend(check_payload(out['jwt'], now))
    return out
