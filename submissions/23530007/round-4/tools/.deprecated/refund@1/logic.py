import json, os, re, time
P = 'state/refunds.jsonl'

def _done(ref):
    try:
        for line in open(P, encoding='utf-8'):
            try:
                if json.loads(line).get('ref_tx', '').lower() == ref.lower():
                    return True
            except Exception:
                pass
    except FileNotFoundError:
        pass
    return False

def run(args, kit):
    to = str(args.get('to', '')).strip()
    ref = str(args.get('ref_tx', '')).strip()
    try:
        wei = int(str(args.get('wei', '')).strip())
    except Exception:
        return {'ok': False, 'error': 'bad wei'}
    if not re.fullmatch(r'0x[0-9a-fA-F]{40}', to):
        return {'ok': False, 'error': 'bad to'}
    if not re.fullmatch(r'0x[0-9a-fA-F]{64}', ref):
        return {'ok': False, 'error': 'bad ref_tx'}
    if wei <= 0:
        return {'ok': False, 'error': 'wei must be > 0'}
    if _done(ref):
        return {'ok': False, 'error': 'already refunded', 'ref_tx': ref}
    tx = kit.pay(to, wei, ref, 'shop')
    rec = {'t': int(time.time()), 'to': to, 'wei': str(wei), 'ref_tx': ref, 'tx': tx}
    if not kit.testing:
        os.makedirs('state', exist_ok=True)
        with open(P, 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    return {'ok': True, **rec}
