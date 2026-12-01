import json, math, re, time, uuid

LEDGER = 'ledger.jsonl'
STATE = 'sales_ledger.json'
RESERVE = 600
ACCEPT = re.compile('(살게|살래|살께|그걸로|그거|결제|주문|구매|좋아요|오케이)')
HAGGLE = re.compile('(깎|싸게|할인|네고|더 저렴|더 싸|비싸|좀 더)')
LARGE = re.compile('([0-9]+) *(개|봉|박스|세트|팩|병|구|통)')

def _floor(cost):
    return math.ceil((cost * 1.1 + 210) / 0.99)

def _state():
    st = None
    try:
        with open(STATE, encoding='utf-8') as f:
            st = json.load(f)
    except Exception:
        st = None
    if not isinstance(st, dict):
        st = {}
    st.setdefault('reserved', {})
    st.setdefault('sessions', {})
    if not isinstance(st['reserved'], dict):
        st['reserved'] = {}
    if not isinstance(st['sessions'], dict):
        st['sessions'] = {}
    return st

def _save(st):
    with open(STATE, 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False)

def _log(rec):
    rec = dict(rec)
    rec['ts'] = int(time.time())
    with open(LEDGER, 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')

def _inventory(args, kit):
    if args.get('_inventory') is not None:
        return args['_inventory']
    import httpx
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    return r.json()

def _words(text):
    return [w for w in re.findall('[가-힣A-Za-z0-9]+', text) if len(w) >= 2]

def _matches(text, units):
    ws = _words(text)
    out = []
    for u in units:
        pieces = [p for p in re.split('[>/ ]', u.get('category', '')) if len(p) >= 2]
        last = pieces[-1] if pieces else ''
        name = u.get('name', '')
        for w in ws:
            if w in name or (last and last in w):
                out.append(u)
                break
    return out

def run(args, kit):
    text = (args.get('text') or '').strip()
    key = str(args.get('context_id') or args.get('task_id') or args.get('claimed_from') or 'anon')
    if not text or not _words(text):
        return {'defer': True}
    m = LARGE.search(text)
    if (m and int(m.group(1)) > 3) or re.search('(도매|대량|납품|박스째)', text):
        return {'defer': True}
    st = _state()
    now = int(time.time())
    st['reserved'] = {k: v for k, v in st['reserved'].items() if v > now}
    inv = _inventory(args, kit)
    units = inv.get('units', [])
    by_id = {u['unit']: u for u in units}
    sess = st['sessions'].get(key)

    if sess and ACCEPT.search(text):
        u = by_id.get(sess['unit'])
        if not u:
            st['sessions'].pop(key, None)
            _save(st)
            return {'reply': '죄송합니다. 방금 그 물건이 다 나갔습니다. 다른 상품을 찾아 드릴까요?', 'state': 'input_required'}
        price = max(int(sess['price']), _floor(u['cost']))
        payload = {'id': uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': price, 'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': int(time.time()), 'unit': u['unit'], 'cert': u.get('cert'), 'claim': u.get('grade')}
        jwt = kit.sign_jwt(payload, 'shop')
        st['reserved'][u['unit']] = now + RESERVE
        _save(st)
        _log({'customer': key, 'message': text, 'sku': u['sku'], 'asked_price': sess['list'], 'final_price': price, 'sold': False, 'result': 'checkout_issued', 'kind': 'deal'})
        return {'reply': u['name'] + ' ' + str(price) + ' 크레딧, 현재 등급 ' + str(u.get('grade')) + '입니다. 아래 결제 영수증으로 주문을 진행해 주세요.', 'data': {'checkout_jwt': jwt}, 'state': 'completed'}

    if sess and HAGGLE.search(text):
        u = by_id.get(sess['unit'])
        if not u:
            st['sessions'].pop(key, None)
            _save(st)
            return {'reply': '죄송합니다. 방금 그 물건이 다 나갔습니다. 다른 상품을 찾아 드릴까요?', 'state': 'input_required'}
        stage = min(sess['stage'] + 1, 3)
        steps = [sess['list'], round(sess['list'] * 0.9), round(sess['list'] * 0.8), sess['floor']]
        price = max(sess['floor'], steps[stage])
        sess['stage'] = stage
        sess['price'] = price
        st['sessions'][key] = sess
        st['reserved'][sess['unit']] = now + RESERVE
        _save(st)
        _log({'customer': key, 'message': text, 'sku': sess['sku'], 'asked_price': sess['list'], 'final_price': price, 'sold': False, 'result': 'haggle_stage_' + str(stage), 'kind': 'inquiry'})
        if price == sess['floor']:
            return {'reply': u['name'] + ' ' + str(price) + ' 크레딧, 이게 최저가입니다. 살 거면 살게요라고 말씀해 주세요.', 'state': 'input_required'}
        return {'reply': u['name'] + ' ' + str(price) + ' 크레딧까지 해 드릴 수 있습니다. 살 거면 살게요라고 말씀해 주세요.', 'state': 'input_required'}

    cands = []
    for u in _matches(text, units):
        if u['list_price'] < _floor(u['cost']):
            continue
        held = st['reserved'].get(u['unit'])
        if held and not (sess and sess['unit'] == u['unit']):
            continue
        cands.append(u)
    if not cands:
        st['sessions'].pop(key, None)
        _save(st)
        _log({'customer': key, 'message': text, 'sku': None, 'asked_price': None, 'final_price': None, 'sold': False, 'result': 'out_of_stock', 'kind': 'out_of_stock'})
        return {'reply': '지금은 그 상품이 재고에 없습니다. 다음 입고 때 다시 확인해 보시겠어요?', 'state': 'completed'}
    cands.sort(key=lambda x: x['list_price'])
    u = cands[0]
    st['sessions'][key] = {'unit': u['unit'], 'sku': u['sku'], 'list': int(u['list_price']), 'floor': _floor(u['cost']), 'stage': 0, 'price': int(u['list_price'])}
    st['reserved'][u['unit']] = now + RESERVE
    _save(st)
    _log({'customer': key, 'message': text, 'sku': u['sku'], 'asked_price': None, 'final_price': int(u['list_price']), 'sold': False, 'result': 'offered_list', 'kind': 'inquiry'})
    return {'reply': u['name'] + ', 현재 등급 ' + str(u.get('grade')) + ', 가격 ' + str(int(u['list_price'])) + ' 크레딧입니다. 흥정하시려면 말씀해 주세요. 사시려면 살게요라고 해 주세요.', 'state': 'input_required'}
