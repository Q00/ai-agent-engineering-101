def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if 'PROMISE_ONCE' in s:
        return {'ok': True, 'note': 'already'}
    old = "            if not seen:\n                open('state/promise_log.jsonl'"
    new = ("            if seen:  # PROMISE_ONCE\n"
           "                _w582 = str(hit[0])\n"
           "                _p582 = chr(51008) if 0xAC00 <= ord(_w582[-1]) <= 0xD7A3 and (ord(_w582[-1]) - 0xAC00) % 28 else chr(45716)\n"
           "                return '죄송해요, ' + _w582 + _p582 + ' 오늘 들여오기 어려울 것 같아요.'\n") + old
    if s.count(old) != 1:
        return {'ok': False, 'err': 'anchor %d' % s.count(old)}
    t = s.replace(old, new)
    compile(t, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'dry': True}
    import os
    open('state/a2a_new_v11_bak_582.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(t)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}