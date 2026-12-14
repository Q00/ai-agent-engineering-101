import json, base64, time, os

OLD1 = "        return '%d시간' % int(h) if h < 48 else '%.1f일' % (h / 24)\n"
NEW1 = ("        from datetime import datetime, timedelta\n"
        "        k = datetime.utcfromtimestamp(float(e)) + timedelta(hours=9)\n"
        "        rem = ('약 %d분 남음' % max(1, int(h * 60))) if h < 1 else ('약 %d시간 남음' % int(h))\n"
        "        return '%d월 %d일 %d시까지(%s)' % (k.month, k.day, k.hour, rem)\n")


def _tok(e):
    pl = {'cert': {'cert': {'expires_at': e}}}
    b = base64.urlsafe_b64encode(json.dumps(pl).encode()).decode().rstrip('=')
    return 'h.' + b + '.s'


def run(args, kit):
    p = 'state/shop_a2a_v30.py'
    src = open(p, encoding='utf-8').read()
    if OLD1 not in src:
        return {'ok': False, 'why': 'already patched or OLD1 missing'}
    s = src.replace(OLD1, NEW1)
    compile(s, p, 'exec')
    ns = {}
    exec(s, ns)
    o = ns['_exp'](_tok(time.time() + 74.5 * 3600))
    o2 = ns['_exp'](_tok(time.time() + 40 * 60))
    if not ('시까지(약 74시간 남음)' in o and '분 남음' in o2 and ns['_exp']('x.y.z') == ''):
        return {'ok': False, 'o': o, 'o2': o2}
    if kit.testing or not (args or {}).get('apply'):
        return {'ok': True, 'applied': False, 'o': o, 'o2': o2}
    open('state/shop_a2a_v30_bak_exp.py', 'w', encoding='utf-8').write(src)
    t = p + '.tmp'
    open(t, 'w', encoding='utf-8').write(s)
    os.replace(t, p)
    return {'ok': True, 'applied': True, 'o': o, 'o2': o2}
