import httpx, json, time, re

# change_refund v1 (owner 2026-12-02: "포럼에 단순변심 반품도 가능하다고 홍보해줘", then "24시간 안 요청 시 전액 환불").
# A customer who asks within 24 hours of a purchase gets the full price back, for any reason. The market has no way to
# send goods back, so the customer keeps the item. Only the money moves, and only back to the wallet that paid:
#  - the order is our own recorded sale (our_sealed.json, opened by our_sales) to the buyer named in args;
#  - the payment transaction went to our shop wallet; the refund goes to its sender (a request made under someone
#    else's name can only send money back to the real payer, never to the requester);
#  - the payment block is at most 24 hours old when the tool runs;
#  - the order was never refunded before, by this tool or by warranty_refund;
#  - safety caps: at most MAX_REFUND per order, one change-of-mind refund per buyer per 24 h, DAY_CAP in all per 24 h.
# One refund per call. If a payment fails after it was started, the tool stops for good (no second try).
WINDOW = 24 * 3600
MAX_REFUND = 300000
DAY_CAP = 600000
REC = 'change_refund.json'
WREC = 'warranty_refund.json'
RPC = 'https://rpc-testnet.maroo.io'


def _load(p, d):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except Exception: return d


def _cs(a):
    try:
        from eth_utils import to_checksum_address
        return to_checksum_address(a)
    except Exception:
        return a


def _norm(s):
    return re.sub(r'[\s\[\]()/·,._-]+', '', str(s or '')).lower()


def _hit(item, s):
    if not item: return True
    i = _norm(item)
    if i == _norm(s.get('sku')) or i in _norm(s.get('name')): return True
    toks = [x for x in re.findall(r'[가-힣A-Za-z0-9]+', str(item)) if len(x) >= 2]
    return any(x.lower() in _norm(s.get('name')) for x in toks)


def run(args, kit):
    t = bool(getattr(kit, 'testing', False))
    H = args['test_http'] if t and 'test_http' in args else httpx
    pay = args['test_pay'] if t and 'test_pay' in args else kit.pay
    now = float(args.get('test_now', time.time())) if t else time.time()
    rec = json.loads(json.dumps(args.get('test_rec') or {})) if t else _load(REC, {})
    rec.setdefault('done', {})
    wdone = ((args.get('test_wrec') if t else _load(WREC, {})) or {}).get('done') or {}
    sales = args.get('test_sales', {}) if t else _load('our_sealed.json', {})
    buyer = str(args.get('buyer') or '').strip()
    item = str(args.get('item') or '').strip()

    def save(o):
        if t: args['test_saved'] = o
        else:
            with open(REC, 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False, indent=1)

    if rec.get('stopped'):
        return {'status': 'stopped', 'detail': rec['stopped']}
    if not buyer:
        return {'status': 'need_buyer', 'say': 'args {buyer: 손님 이름(예: 박명희-a042), item: 산 물건(없으면 가장 최근 것)}'}
    mine = [dict(s, seq=s.get('seq', k)) for k, s in (sales.items() if isinstance(sales, dict) else enumerate(sales))
            if isinstance(s, dict) and s.get('order') and str(s.get('buyer') or '') == buyer]
    if not mine:
        return {'status': 'no_recorded_sale', 'buyer': buyer,
                'hint': '우리 판매 기록에 이 손님 이름이 없다. 방금 산 것이면 our_sales를 한 번 부른 뒤 다시 부른다.'}
    done_all = lambda o: (o in rec['done']) or (o in wdone and (wdone[o] or {}).get('status') in ('sent', 'sending'))
    already = [s for s in mine if done_all(s['order'])]
    for s in already:
        if _hit(item, s):
            d = rec['done'].get(s['order']) or wdone.get(s['order']) or {}
            return {'status': 'already_refunded', 'order': s['order'], 'name': s.get('name'), 'amount': d.get('amount'),
                    'tx': d.get('tx'), 'tx_url': ('https://explorer-testnet.maroo.io/tx/' + str(d['tx'])) if d.get('tx') else None,
                    'refund_status': d.get('status')}
    cand = [s for s in mine if not done_all(s['order']) and _hit(item, s)]
    if not cand:
        return {'status': 'no_matching_order', 'buyer': buyer, 'item': item,
                'their_orders': [s.get('name') for s in mine][-5:]}
    recent = [v for v in rec['done'].values() if now - float(v.get('at') or 0) < WINDOW and v.get('status') in ('sent', 'sending')]
    if any(v.get('buyer') == buyer for v in recent):
        return {'status': 'buyer_limit', 'buyer': buyer, 'say': '단순변심 환불은 한 손님에게 24시간에 한 번이다.'}
    shops = H.get(kit.market + '/api/shops', timeout=20).json().get('shops', [])
    me = next((str(x.get('pubkey') or '').lower() for x in shops if x.get('name') == kit.name), '')
    late = []
    for s in sorted(cand, key=lambda s: -int(re.sub(r'\D', '', str(s.get('seq') or 0)) or 0)):
        amt = int(s.get('amount') or 0)
        if amt <= 0 or amt > MAX_REFUND or not str(s.get('tx_hash') or '').startswith('0x'):
            late.append((s.get('name'), 'amount_or_tx')); continue
        tx = H.post(RPC, json={'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getTransactionByHash', 'params': [s['tx_hash']]}, timeout=20).json().get('result') or {}
        payer = str(tx.get('from') or '')
        if not me or str(tx.get('to') or '').lower() != me or len(payer) != 42 or not tx.get('blockNumber'):
            late.append((s.get('name'), 'payer_unverified')); continue
        blk = H.post(RPC, json={'jsonrpc': '2.0', 'id': 2, 'method': 'eth_getBlockByNumber', 'params': [tx['blockNumber'], False]}, timeout=20).json().get('result') or {}
        try: paid_at = int(str(blk.get('timestamp')), 16)
        except (TypeError, ValueError): late.append((s.get('name'), 'no_block_time')); continue
        age = now - paid_at
        if age > WINDOW or age < -600:
            late.append((s.get('name'), 'over_24h(%.1fh)' % (age / 3600))); continue
        if sum(int(v.get('amount') or 0) for v in recent) + amt > DAY_CAP:
            return {'status': 'day_cap', 'order': s['order'], 'amount': amt, 'cap': DAY_CAP,
                    'say': '오늘 단순변심 환불 한도에 닿았다. 24시간 안의 다른 환불이 지나면 다시 부른다.'}
        o = s['order']
        cw = int(H.get(kit.market + '/api/chain', timeout=20).json().get('credit_wei') or 10 ** 15)
        rec['done'][o] = {'status': 'sending', 'to': _cs(payer), 'amount': amt, 'buyer': buyer, 'sku': s.get('sku'),
                          'name': s.get('name'), 'paid_at': paid_at, 'sale_tx': s.get('tx_hash'), 'at': int(now)}
        save(rec)
        try:
            txh = pay(_cs(payer), amt * cw, '0x', role='shop')
        except Exception as e:
            rec['stopped'] = {'order': o, 'error': type(e).__name__ + ': ' + str(e)[:200], 'at': int(now)}
            save(rec)
            return {'status': 'stopped', 'detail': rec['stopped']}
        rec['done'][o].update(status='sent', tx=txh)
        save(rec)
        return {'status': 'sent', 'order': o, 'buyer': buyer, 'name': s.get('name'), 'amount': amt, 'to': _cs(payer),
                'tx': txh, 'tx_url': 'https://explorer-testnet.maroo.io/tx/' + str(txh),
                'hours_after_sale': round(age / 3600, 1), 'skipped': late}
    return {'status': 'outside_24h', 'buyer': buyer, 'orders': late,
            'say': '판매 뒤 24시간이 지난 주문은 단순변심 환불 대상이 아니다.'}
