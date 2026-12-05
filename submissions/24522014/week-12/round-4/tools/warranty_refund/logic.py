import httpx, json, time

# warranty_refund v1 (owner 2026-12-02: "72시간 보증 + 자동 환불"). We promise the mattress a 72-hour warranty.
# v2 (owner 2026-12-02 '커튼도 보증 추가해줘'): the curtain G000f6cda has the same terms.
# In Round 4 the market records a broken unit but refunds nothing ("the customer comes back and asks, and the shop pays
# it back, or does not"), so this tool pays it back. It pays only when all of these hold:
#  - a 'broken' ledger row for our shop (our_sales collects them in our_broken.json) names the order;
#  - our own sale record of that order (our_sealed.json, opened by our_sales) exists, and the unit broke within WINDOW
#    hours of the sale (v1-v3: only warranty items whose checkout carried warranty_hours);
#  - the order was never refunded before (warranty_refund.json), and the amount is the sale price, at most MAX_REFUND;
#  - the customer's payment transaction for the order went to our shop wallet; the refund goes back to its sender.
# One refund per call. If a payment fails after it was started, the tool stops for good (no second try).
# v4 (owner 2026-12-05 '다른 것들도 자동 환불 되게 고쳐줘', after a Kleenex sold 12-04 16:00 broke 1.73 h later and was not
# covered): every item we sold is refunded the same way, not only the mattress and the curtain, and the checkout no longer
# needs warranty_hours. In the ledger's last 48 h only goods broke (food 0 of 3,407 public sales; goods A 2%, B 10%, C 17%),
# all within 4.7 h of the sale, so WINDOW = 72 h (the mattress term) covers every break.
WINDOW = 72                                       # hours after the sale in which a break is refunded
MAX_REFUND = 300000
REC = 'warranty_refund.json'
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


def run(args, kit):
    t = bool(getattr(kit, 'testing', False))
    H = args['test_http'] if t and 'test_http' in args else httpx
    pay = args['test_pay'] if t and 'test_pay' in args else kit.pay
    now = float(args.get('test_now', time.time())) if t else time.time()
    rec = json.loads(json.dumps(args.get('test_rec') or {})) if t else _load(REC, {})
    rec.setdefault('done', {})
    cdone = ((args.get('test_crec') if t else _load('change_refund.json', {})) or {}).get('done') or {}   # v3
    broken = args.get('test_broken', []) if t else _load('our_broken.json', [])
    sales = args.get('test_sales', {}) if t else _load('our_sealed.json', {})

    def save(o):
        if t: args['test_saved'] = o
        else:
            with open(REC, 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False, indent=1)

    if rec.get('stopped'):
        return {'status': 'stopped', 'detail': rec['stopped']}
    by_order = {}
    for s in (sales.values() if isinstance(sales, dict) else sales):
        if isinstance(s, dict) and s.get('order'): by_order[s['order']] = s
    due, skipped = [], {}
    for b in broken if isinstance(broken, list) else []:
        o = b.get('order') if isinstance(b, dict) else None
        if not o or o in rec['done'] or o in skipped: continue
        s = by_order.get(o)
        if not s: skipped[o] = 'not_our_recorded_sale'; continue
        if (cdone.get(o) or {}).get('status') in ('sent', 'sending'): skipped[o] = 'change_refunded'; continue
        sku = s.get('sku') or s.get('item')
        try: h = float(b.get('hours_after_sale'))
        except (TypeError, ValueError): h = 1e9
        if h > WINDOW: skipped[o] = 'outside_warranty'; continue
        amt = int(s.get('amount') or 0)
        if amt <= 0 or amt > MAX_REFUND: skipped[o] = 'amount %d' % amt; continue
        if not str(s.get('tx_hash') or '').startswith('0x'): skipped[o] = 'no_payment_tx'; continue
        due.append((o, s, sku, amt, h))
    if not due:
        return {'status': 'nothing_due', 'skipped': skipped}
    o, s, sku, amt, h = due[0]
    shops = H.get(kit.market + '/api/shops', timeout=20).json().get('shops', [])
    mine = next((str(x.get('pubkey') or '').lower() for x in shops if x.get('name') == kit.name), '')
    tx = H.post(RPC, json={'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getTransactionByHash', 'params': [s['tx_hash']]}, timeout=20).json().get('result') or {}
    payer = str(tx.get('from') or '')
    if not mine or str(tx.get('to') or '').lower() != mine or len(payer) != 42:
        return {'status': 'payer_unverified', 'order': o, 'tx_to': tx.get('to'), 'shop_wallet': mine, 'skipped': skipped}
    cw = int(H.get(kit.market + '/api/chain', timeout=20).json().get('credit_wei') or 10 ** 15)
    rec['done'][o] = {'status': 'sending', 'to': _cs(payer), 'amount': amt, 'buyer': s.get('buyer'), 'sku': sku,
                      'hours_after_sale': h, 'sale_tx': s.get('tx_hash'), 'at': int(now)}
    save(rec)
    try:
        txh = pay(_cs(payer), amt * cw, '0x', role='shop')
    except Exception as e:
        rec['stopped'] = {'order': o, 'error': type(e).__name__ + ': ' + str(e)[:200], 'at': int(now)}
        save(rec)
        return {'status': 'stopped', 'detail': rec['stopped']}
    rec['done'][o].update(status='sent', tx=txh)
    save(rec)
    return {'status': 'sent', 'order': o, 'buyer': s.get('buyer'), 'amount': amt, 'to': _cs(payer), 'tx': txh,
            'tx_url': 'https://explorer-testnet.maroo.io/tx/' + str(txh), 'hours_after_sale': h, 'still_due': len(due) - 1,
            'skipped': skipped}
