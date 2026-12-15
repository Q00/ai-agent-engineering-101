"""Runs the official forge_runner.main unchanged (permission guard, Kit, signer client) with one test-only
substitution: httpx.get/post serve a stateful fixture market (JSON file). Adapted from ../c2_worker_shim.py; the quote
unit's grade/kind/expires_at come from the fixture offer so grade/life/kind negatives use the real worker path.
argv: <scripts/round4 dir> <tool dir> call|test <market state json>"""
import json, sys
scripts, tool, mode, state_path = sys.argv[1:5]
sys.path.insert(0, scripts)
import httpx, forge_runner
import builtins
fixture_open = builtins.open  # fixture server persistence, not a permission grant to the tool


def load():
    with fixture_open(state_path, encoding='utf-8') as f:
        return json.load(f)


def save(s):
    with fixture_open(state_path, 'w', encoding='utf-8') as f:
        json.dump(s, f)


class R:
    def __init__(s, code, body):
        s.status_code, s.body = code, body

    def json(s):
        return json.loads(json.dumps(s.body))


def fake_get(url, **kw):
    s = load()
    s['log'].append(['GET', url.split('/api/')[-1]])
    save(s)
    if url.endswith('/api/inventory'):
        return R(200, {'units': s['inventory']})
    if url.endswith('/api/chain'):
        return R(200, {'credit_wei': s['credit_wei'], 'chain_id': 1})
    raise PermissionError('fixture: no other market HTTP')


def fake_post(url, json=None, **kw):
    s = load()
    s['log'].append(['POST', url.split('/api/')[-1], sorted(json or {})])
    save(s)
    if not url.endswith('/api/supply'):
        raise PermissionError('fixture: no other market HTTP')
    if 'quote' in (json or {}):                                   # confirm
        q = s['quotes'].get(json['quote'])
        if q is None or not str(json.get('tx_hash', '')).startswith('0x'):
            return R(400, {'error': 'unknown quote'})
        unit = dict(q['unit'], cert={'cert': dict(q['unit'], shop='kimchyoungman'), 'sig': 'fixture-sig'})
        s['inventory'].append(unit)
        s['confirmed'].append(json)
        save(s)
        return R(200, {'ok': True, 'units': [unit], 'certificate': unit['cert']})
    o = s['offer']
    if o is None:
        return R(429, {'error': 'supply is closed', 'wait': 900.0, 'opens_at': 1, 'closes_at': 2})
    qid = 'q-%d' % (len(s['quotes']) + 1)
    unit = {'sku': json['sku'], 'unit': 'u-new%07d' % len(s['quotes']), 'kind': o.get('unit_kind', 'food'),
            'grade': o.get('unit_grade', 'A'), 'expires_at': o['unit_expires_at']}
    s['quotes'][qid] = {'unit': unit}
    total = o['goods'] + o['storage'] + o['fees'] + o['forum_fees']
    body = {'quote': qid, 'total': total, 'goods': o['goods'], 'storage': o['storage'], 'fees': o['fees'],
            'forum_fees': o['forum_fees'], 'units': [unit], 'expires_at': o['expires_at'],
            'pay': {'to': o['to'], 'wei': str(total * s['credit_wei']), 'data': o['data']}}
    save(s)
    body.update(o.get("response_patch", {}))
    return R(402, body)


httpx.get, httpx.post = fake_get, fake_post
sys.argv = [forge_runner.__file__, tool, mode]
forge_runner.main()
