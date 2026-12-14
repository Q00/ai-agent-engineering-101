import json, os, re, time, fcntl, httpx

RPC = 'https://rpc-testnet.maroo.io'
EXP = 'https://explorer-testnet.maroo.io/blockscout/api/v2/addresses/'
CREDIT = 10 ** 15
LOG = 'logs/refunds.jsonl'
UNSIGNED = 'Transaction had invalid fields'  # raised while building the transaction, before it is signed

def entry(kit, seq, kind, order):
    r = httpx.get(kit.market.rstrip('/') + '/api/ledger', params={'after': seq - 1}, timeout=30)
    r.raise_for_status()
    for x in r.json():
        if x['seq'] == seq and x['kind'] == kind and x['data'].get('order') == order:
            return x['data']
    raise ValueError(kind + ' entry not found')

def rpc(method, h):
    r = httpx.post(RPC, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': [h]}, timeout=25)
    r.raise_for_status()
    v = r.json().get('result')
    if not v:
        raise ValueError(method + ' gave no result')
    return v

def checksum(addr):
    r = httpx.get(EXP + addr, timeout=30)
    r.raise_for_status()
    h = r.json()['hash']
    if h.lower() != addr.lower():
        raise ValueError('explorer gave a different address')
    return h

def prior(buyer, shop, block):
    # ponytail: any transfer from us after the sale blocks the refund, even one for another order; check by hand then
    r = httpx.get(EXP + buyer + '/transactions', params={'filter': 'to'}, timeout=30)
    r.raise_for_status()
    j = r.json()
    items = j['items']
    blocks = [int(x['block_number']) for x in items if x.get('block_number') is not None]
    if j.get('next_page_params') and not (blocks and min(blocks) <= block):
        raise ValueError('explorer page does not reach the sale')
    return [x['hash'] for x in items if x['from']['hash'].lower() == shop and (x.get('block_number') is None or int(x['block_number']) > block)]

def blocked(lines, order):
    recs = [x for x in (json.loads(l) for l in lines if l.strip()) if x.get('order') == order]
    if not recs:
        return False
    if any(x.get('state') == 'paid' for x in recs):
        return True
    last = recs[-1]
    return not (last.get('state') == 'unclear' and UNSIGNED in str(last.get('error')))

def check(order, sseq, bseq, kit):
    s, b = entry(kit, sseq, 'settle', order), entry(kit, bseq, 'broken', order)
    if s['unit'] != b['unit'] or s['buyer'] != b['buyer']:
        raise ValueError('settle and broken do not match')
    if not float(b['hours_after_sale']) <= float(s.get('warranty_hours') or 0):
        raise ValueError('outside warranty')
    if b.get('refunded'):
        raise ValueError('ledger says refunded')
    t, rc = rpc('eth_getTransactionByHash', s['tx_hash']), rpc('eth_getTransactionReceipt', s['tx_hash'])
    shop = kit.address('shop').lower()
    if int(rc['status'], 16) != 1 or t['to'].lower() != shop:
        raise ValueError('settlement transfer did not reach our wallet')
    wei = int(t['value'], 16)
    if not 0 < wei <= 1000 * CREDIT:
        raise ValueError('amount outside limit')
    done = prior(t['from'], shop, int(t['blockNumber'], 16))
    if done:
        raise ValueError('already paid after the sale: ' + done[0])
    return checksum(t['from']), wei, s['buyer']

def run(args, kit):
    order = str(args.get('order') or '')
    if not re.fullmatch(r'o-[0-9a-f]{12}', order):
        return {'error': 'bad order'}
    if kit.testing and 'lines' in args:
        return {'blocked': blocked(args['lines'], order)}
    dry = args.get('dry', True) is not False or kit.testing
    try:
        to, wei, buyer = check(order, int(args['settle_seq']), int(args['broken_seq']), kit)
    except Exception as e:
        return {'error': type(e).__name__ + ': ' + str(e)[:200], 'sent': False}
    out = {'order': order, 'buyer': buyer, 'to': to, 'credits': wei / CREDIT}
    if dry:
        return dict(out, dry=True, sent=False)
    os.makedirs('logs', exist_ok=True)
    with open(LOG, 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        if blocked(f.readlines(), order):
            return {'error': 'refund already recorded for this order', 'sent': False}
        def rec(state, **k):
            f.write(json.dumps(dict(out, ts=int(time.time()), state=state, **k), ensure_ascii=False) + '\n')
            f.flush()
            os.fsync(f.fileno())
        rec('pending')  # before paying: an unclear result must never be paid twice
        try:
            h = kit.pay(to, wei, '0x' + ('refund:' + order).encode().hex(), 'shop')
        except Exception as e:
            rec('unclear', error=str(e)[:200])
            return dict(out, sent=None, error='pay result unclear, check the chain: ' + str(e)[:200])
        rec('paid', tx=str(h))
        return dict(out, sent=True, tx=str(h))
