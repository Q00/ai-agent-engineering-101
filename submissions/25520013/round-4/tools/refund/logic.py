import json, time
def rd(p, d):
    try: return json.load(open(p))
    except Exception: return d
def run(a, kit):
    f = a.get('fixture') or {}
    ap = f['approved'] if 'approved' in f else rd('data/refunds_approved.json', [])
    done = f['done'] if 'done' in f else rd('data/refunds_done.json', [])
    ids = {x.get('id') for x in done}
    pend = [x for x in ap if x.get('id') and x['id'] not in ids]
    if a.get('dry'): return {'pending': [x['id'] for x in pend][:4], 'count': len(pend)}
    from eth_utils import to_checksum_address
    t0 = time.time(); paid = []
    for x in pend[:4]:
        if time.time() - t0 > 50: break
        try:
            tx = kit.pay(to_checksum_address(x['address']), str(int(x['credits']) * 10**15), '0x', 'shop'); rec = {'id': x['id'], 'tx': tx, 'ts': int(time.time())}
        except Exception as e:
            rec = {'id': x['id'], 'tx': None, 'error': str(e)[:200], 'ts': int(time.time())}
        done.append(rec); open('data/refunds_done.json', 'w').write(json.dumps(done, ensure_ascii=False)); paid.append(rec)
    return {'paid': paid, 'left': len(pend) - len(paid)}