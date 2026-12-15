"""User-approved owner clearance (2026-12-01, "10,000 이상, 24시간") for the ONE C unit u-dd53f4c44960.
select(svc)      : fixed owner RPC body (empty request). Facts = mandate + fresh authenticated inventory + public ledger
                   history of this SKU by grade + storage accrual + fee table. Exactly ONE svc.model.complete with
                   WORLD+FORMAT; reply must SELECT_PRICE (int, floor <= price <= list price) or HOLD. No retry. Sealed.
parent documents : registry_with_price (only this SKU's price_credits changes) + staging_activation (reader record with
                   accepted False / generation_only True, all closure pins unchanged). No producer/cost data is touched.
activation       : Parent-HMAC sale activation whose price_source is the owner mandate + sealed selection."""
import hashlib, hmac, json, os, secrets, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SKU, UNIT, GRADE = 'Ge7c7a1f6', 'u-dd53f4c44960', 'C'
REGISTRY = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
READER_ACTIVATION = 'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json'
MANDATE = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_clearance_v1/OWNER_CLEARANCE_MANDATE.json')
STATE = ROOT / '.kit' / 'clearance_private'          # persistent, tool-denied (.kit), never scratch
LEDGER_CACHE = ROOT / 'evaluation' / 'sales-monitor-30m' / 'price_snapshot_ledger.json'
SELECTION_TTL = 1800
LIST_PRICE = 26500
FACTS_MARK = 'FACTS_JSON:'


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode('utf-8')).hexdigest()


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def _excl(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o600)
    try:
        os.write(fd, json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=1).encode('utf-8')); os.fsync(fd)
    finally:
        os.close(fd)


def load_mandate(path=MANDATE, now=None):
    raw = Path(path).read_bytes(); m = json.loads(raw)
    now = time.time() if now is None else now
    if not (m.get('schema') == 'owner-clearance-mandate-v1' and (m.get('sku'), m.get('unit'), m.get('grade')) == (SKU, UNIT, GRADE)
            and m.get('quantity') == 1 and type(m.get('min_price_credits')) is int and now < m.get('expires_at', 0)):
        raise ValueError('mandate_invalid_or_expired')
    return m, sha(raw)


def ledger_history(cache=LEDGER_CACHE, market='https://market.ourolabs.ai', now=None, fetch=True):
    """Public ledger settles of this SKU by grade (round 4). Local monitor cache + fresh public tail."""
    c = json.loads(Path(cache).read_text(encoding='utf-8'))
    rows = list(c.get('rows') if isinstance(c, dict) else c)
    cur = max(r['seq'] for r in rows)
    if fetch:
        for _ in range(40):
            with urllib.request.urlopen(market + '/api/ledger?since=%d&limit=500' % cur, timeout=20) as f:
                page = json.loads(f.read())
            page = page.get('rows', page) if isinstance(page, dict) else page
            if not page:
                break
            rows += page; cur = max(r['seq'] for r in page)
            if len(page) < 500:
                break
    now = time.time() if now is None else now
    out = {}
    for r in rows:
        d = r.get('data') or {}
        if r.get('kind') == 'settle' and r.get('round') == 4 and d.get('sku') == SKU:
            out.setdefault(d.get('grade'), []).append((r['ts'], d.get('amount')))
    hist = {}
    for g, v in out.items():
        v.sort()
        hist[g] = {'count': len(v), 'last_at': v[-1][0], 'hours_since_last': round((now - v[-1][0]) / 3600, 1),
                   'recent_prices': [a for _, a in v[-8:]], 'last_24h': sum(1 for t, _ in v if t > now - 86400)}
    return hist, cur


def facts(svc, now=None, fetch=True, mandate_path=MANDATE):
    import maroo
    now = time.time() if now is None else now
    m, msha = load_mandate(mandate_path, now=now)
    market = svc.kit.mk.Market(svc.ctx['market']); market.token = svc.ctx['tokens']
    r = market.call('GET', '/api/inventory', 'shop'); r.raise_for_status(); inv = r.json()
    mine = [u for u in inv.get('units', []) if isinstance(u, dict) and u.get('unit') == UNIT]
    if len(mine) != 1 or mine[0].get('grade') != GRADE or mine[0].get('sku') != SKU:
        raise ValueError('unit_absent_or_grade_changed')
    u = mine[0]
    spd = inv.get('storage_per_day')
    hist, cursor = ledger_history(market=svc.ctx['market'].rstrip('/'), now=now, fetch=fetch)
    fees = {p: maroo.fees(p)['shop'] for p in (10000, 11000, 12000, 13000, 14000, 15000)}
    return {'schema': 'owner-clearance-selection-facts-v1', 'unit': UNIT, 'sku': SKU, 'grade': GRADE,
            'product_name': u.get('name'), 'list_price': u.get('list_price'), 'unit_cost': u.get('cost'),
            'supplied_at': u.get('supplied_at'), 'owner_mandate': {'min_price_credits': m['min_price_credits'],
            'expires_at': m['expires_at'], 'user_words': m.get('user_words'), 'sha256': msha},
            'storage': {'per_day_rate_on_goods_cost': spd, 'this_unit_accrual_per_day': round(spd * u['cost'], 1) if spd else None,
                        'whole_shop_due_now': inv.get('storage_due_with_next_lot')},
            'grade_decay': {'goods_lose_a_grade_every_hours': inv.get('goods_lose_a_grade_every_hours')},
            'market_history_by_grade': hist, 'ledger_cursor': cursor, 'shop_fee_by_price': fees,
            'accounting_cost_reference': {'acquisition_paid_plus_gas': 8757.175, 'note': 'sunk; below-cost sale approved by owner'},
            'question': ('Owner approved clearing this ONE unit at >= min_price_credits until expires_at. Choose the price '
                         'most likely to sell soon to an AI buyer given the grade history, or HOLD. Never below the floor.')}


BRIEF = ('OWNER CLEARANCE PRICE SELECTION (one existing unit; no purchase, no payment). Read FACTS below. Answer with ONE '
         'reply move whose args.data is exactly {"nonce", "input_digest", "decision": "SELECT_PRICE" or "HOLD", '
         '"price_credits": int or null, "unit", "sku", "grade"}. price_credits must be an integer >= owner_mandate.'
         'min_price_credits and <= list_price. Use the given nonce and input_digest verbatim.')


def _strict(text):
    def pairs(kv):
        d = {}
        for k, v in kv:
            if k in d:
                raise ValueError('duplicate key')
            d[k] = v
        return d
    t = text.strip()
    if t.startswith('```'):
        t = t.strip('`'); t = t[t.index('{'):] if '{' in t else t
    return json.loads(t, object_pairs_hook=pairs)


def validate(reply, f, nonce, digest):
    args = reply.get('args') if isinstance(reply, dict) else None
    data = args.get('data') if isinstance(args, dict) else None
    if reply.get('action') != 'reply' or not isinstance(data, dict):
        raise ValueError('reply_shape')
    if (data.get('nonce'), data.get('input_digest'), data.get('unit'), data.get('sku'), data.get('grade')) != (nonce, digest, UNIT, SKU, GRADE):
        raise ValueError('reply_binding')
    if data.get('decision') == 'HOLD':
        return 'hold', None
    p = data.get('price_credits')
    if data.get('decision') != 'SELECT_PRICE' or type(p) is not int:
        raise ValueError('reply_decision')
    if not (f['owner_mandate']['min_price_credits'] <= p <= min(LIST_PRICE, f.get('list_price') or LIST_PRICE)):
        raise ValueError('price_outside_mandate')
    return 'selected', p


def select(svc, state=STATE, now=None, fetch=True, mandate_path=MANDATE):
    now = time.time() if now is None else now
    try:
        f = facts(svc, now=now, fetch=fetch, mandate_path=mandate_path)
    except Exception as e:
        return 409, {'ok': False, 'error': 'facts_unavailable', 'error_class': type(e).__name__}
    nonce = 'cl-' + secrets.token_hex(16)
    f['nonce'] = nonce
    digest = sha(canon(f))
    f['input_digest'] = digest
    _excl(Path(state) / 'intents' / (nonce + '.json'), {'at': now, 'input_digest': digest})
    system = svc.kit.WORLD + '\n\n' + svc.kit.FORMAT
    user = BRIEF + '\n' + FACTS_MARK + json.dumps(f, ensure_ascii=False, sort_keys=True)
    rec = {'schema': 'owner-clearance-selection-v1', 'nonce': nonce, 'input_digest': digest, 'issued_at': now,
           'ttl_expires_at': now + SELECTION_TTL, 'facts': f, 'system_sha256': sha(system), 'user_sha256': sha(user),
           'context': {'wallet': svc.ctx['addresses']['shop'], 'shop_url': svc.ctx.get('shop_url'), 'market': svc.ctx['market']}}
    try:
        text = svc.model.complete([{'role': 'system', 'content': system}, {'role': 'user', 'content': user}], max_tokens=1500, timeout=170)
    except Exception as e:
        rec.update(outcome='model_error', error_class=type(e).__name__)
        _excl(Path(state) / 'sealed' / (nonce + '.json'), rec)
        return 502, {'ok': False, 'error': 'model_error', 'nonce': nonce}
    raw = text if isinstance(text, str) else json.dumps(text)
    rec['raw_model_reply_sha256'] = sha(raw)
    (Path(state) / 'raw').mkdir(parents=True, exist_ok=True)
    (Path(state) / 'raw' / (nonce + '.txt')).write_text(raw, encoding='utf-8')
    try:
        outcome, price = validate(_strict(raw), f, nonce, digest)
    except ValueError as e:
        outcome, price = 'rejected', None; rec['reason'] = str(e)
    rec.update(outcome=outcome, selected_price=price)
    _excl(Path(state) / 'sealed' / (nonce + '.json'), rec)
    return (200 if outcome != 'rejected' else 422), {'ok': outcome != 'rejected', 'outcome': outcome, 'nonce': nonce,
                                                     'price': price, 'reason': rec.get('reason')}


def load_selection(nonce, state=STATE, now=None):
    p = Path(state) / 'sealed' / (nonce + '.json'); raw = p.read_bytes(); s = json.loads(raw)
    now = time.time() if now is None else now
    if s.get('outcome') != 'selected' or not (s['issued_at'] <= now < s['ttl_expires_at']) or type(s.get('selected_price')) is not int:
        raise ValueError('selection_not_usable')
    if sha(canon({k: v for k, v in s['facts'].items() if k != 'input_digest'})) != s['input_digest']:
        raise ValueError('selection_facts_digest')
    return s, sha(raw)


def registry_with_price(root, price):
    reg = json.loads((Path(root) / REGISTRY).read_text(encoding='utf-8'))
    before = json.loads(json.dumps(reg))
    e = reg['checkout_registry'][SKU]
    if set(e) != {'tool', 'logic_sha256', 'price_credits', 'journal_id', 'kind'}:
        raise ValueError('registry_entry_shape')
    e['price_credits'] = int(price)
    before['checkout_registry'][SKU]['price_credits'] = int(price)
    assert before == reg
    return reg


def staging_activation(root):
    a = json.loads((Path(root) / READER_ACTIVATION).read_text(encoding='utf-8'))
    a['accepted'] = False
    a['generation_only'] = True
    return a


def build_activation(ss, root, sel, sel_sha, mandate, mandate_sha, mandate_path, mode, key, generation, now, ttl=3600):
    price = sel['selected_price']
    ctx = sel['context']
    not_after = min(now + ttl, mandate['expires_at'])
    kind = ss.CLEARANCE_KINDS[mode]
    a = {'schema': ss.SCHEMA, 'sku': SKU, 'unit': UNIT, 'grade': GRADE,
         'activation_id': 'clr-' + sel['nonce'][3:27] + '-g%d' % generation, 'price': price,
         'shop_url': ctx['shop_url'], 'created_at': now, 'not_after': not_after,
         'price_source': {'kind': kind, 'mandate_path': str(mandate_path), 'mandate_sha256': mandate_sha,
                          'floor': mandate['min_price_credits'], 'mandate_expires_at': mandate['expires_at'],
                          'selection_sha256': sel_sha, 'selection_nonce': sel['nonce'], 'registry_price': price,
                          'consumer': 'price_reader.price_for (original, STAGING -> Parent registry)'},
         'bind': ss.binding(root, ctx['wallet'], ctx['shop_url'], ctx['market'], generation)}
    return ss.sign_authority(a, key)
