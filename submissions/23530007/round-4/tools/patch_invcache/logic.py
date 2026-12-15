import os

NEW = '''def st_inventory(kit):
    import httpx, threading
    c = st_load(P_INV, {})
    try:
        age = time.time() - float(c.get('t', 0))
    except Exception:
        age = 1e9
    if age < 10 and isinstance(c.get('inv'), dict):
        return c['inv']
    box = {}
    def _get():
        try:
            r = httpx.get(kit.market + '/api/inventory', headers=st_auth(kit), timeout=httpx.Timeout(2.0, connect=1.0))
            r.raise_for_status()
            box['inv'] = r.json()
        except Exception as e:
            box['err'] = e
    th = threading.Thread(target=_get, daemon=True)
    th.start()
    th.join(2.5)
    if isinstance(box.get('inv'), dict):
        st_save(kit, P_INV, {'t': time.time(), 'inv': box['inv']})
        return box['inv']
    if age < 60 and isinstance(c.get('inv'), dict):
        return c['inv']
    if 'err' in box:
        raise box['err']
    raise TimeoutError('inventory slow')
'''

P = 'state/a2a_state_base.py'


def patched(src):
    a = src.find('def st_inventory(kit):')
    b = src.find('\n\n\ndef st_shelf', a)
    if a < 0 or b < 0:
        return None
    return src[:a] + NEW.rstrip('\n') + src[b:]


def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if 'th.join(2.5)' in src:
        return {'ok': True, 'already': True}
    new = patched(src)
    if new is None:
        return {'ok': False, 'err': 'block not found'}
    compile(new, P, 'exec')
    ns = {}
    exec(new, ns)
    if 'st_inventory' not in ns:
        return {'ok': False, 'err': 'no st_inventory'}
    if args.get('apply') and not kit.testing:
        open('state/a2a_state_base_bak421b.py', 'w', encoding='utf-8').write(src)
        tmp = P + '.tmp'
        open(tmp, 'w', encoding='utf-8').write(new)
        os.replace(tmp, P)
        return {'ok': True, 'applied': True, 'len': len(new)}
    return {'ok': True, 'applied': False, 'len': len(new)}
