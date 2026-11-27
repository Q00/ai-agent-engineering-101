import os, re

OLD = "    return '기한 %d일 남음' % int(h // 24) if h >= 48 else '기한 %d시간 남음' % int(h)\n"
NEW = ("    import time as _t\n"
       "    _e = _t.time() + h * 3600 + 32400\n"
       "    _d = int(_e // 86400) - int((_t.time() + 32400) // 86400)\n"
       "    _w = {0: '오늘', 1: '내일', 2: '모레'}.get(_d) or ('%d일 뒤' % _d if False else _t.strftime('%m/%d', _t.gmtime(_e)))\n"
       "    return '기한 %d시간(%s %d시까지)' % (int(h), _w, _t.gmtime(_e).tm_hour)\n")

def run(args, kit):
    p = 'state/a2a_new_base.py'
    if not os.path.exists(p):
        return {'ok': False, 'err': 'no file'}
    s = open(p, encoding='utf-8').read()
    if OLD not in s:
        return {'ok': False, 'err': 'old line not found (already patched?)', 'has_new': NEW in s}
    n = s.replace(OLD, NEW)
    ns = {}
    compile(n, 'x', 'exec')
    m = re.search(r'def _left\(q\):.*?(?=\n\ndef )', n, re.S)
    exec(m.group(0), ns)
    out = [ns['_left']({'goods': False, 'left_h': h}) for h in (72, 5, 500)]
    if any('일 남음' in o or '시간(' not in o for o in out):
        return {'ok': False, 'out': out}
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_base_bak394.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(n)
        os.replace(p + '.tmp', p)
    return {'ok': True, 'sample': out, 'applied': bool(args.get('apply')) and not kit.testing}