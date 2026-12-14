import os

NEW = '''QMF = 'state/quoted_mem.json'

def qmem_load():
    try:
        m = json.load(open(QMF, encoding='utf-8'))
        return m if isinstance(m, dict) else {}
    except Exception:
        return {}

def qmem_save(m, now):
    try:
        m = {k: v for k, v in m.items() if isinstance(v, list) and len(v) == 2 and now - v[0] < 86400}
        json.dump(m, open(QMF + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(QMF + '.tmp', QMF)
    except Exception:
        pass

def mem_apply(r, kit, who, mem, now):
    qm = mem if kit.testing else qmem_load()
    try:
        r = qm_lower(r, kit, who, qm, now)
    except Exception:
        pass
    r = mem_apply0(r, kit, who, mem, now)
    try:
        qm_rec(r, who, qm, now)
    except Exception:
        pass
    if not kit.testing:
        qmem_save(qm, now)
    return r

'''

def run(args, kit):
    p = 'state/shop_a2a_v50.py'
    src = open(p, encoding='utf-8').read()
    if 'quoted_mem.json' in src:
        return {'status': 'already'}
    a = src.find('def mem_apply(r, kit, who, mem, now):')
    b = src.find('def run0(args, kit):')
    if a < 0 or b < a:
        return {'error': 'markers'}
    new = src[:a] + NEW + src[b:]
    compile(new, p, 'exec')
    if not (args or {}).get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'len': len(new)}
    open('state/shop_a2a_v50_bak_576.py', 'w', encoding='utf-8').write(src)
    open(p + '.tmp', 'w', encoding='utf-8').write(new)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}
