import re
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if 'CLR406' in s:
        return {'ok': True, 'note': 'already patched'}
    old1 = "        if _noc(a, kit, who, bool(NOC.search(text)), now):\n"
    new1 = "        noc_on = _noc(a, kit, who, bool(NOC.search(text)), now)\n        if noc_on:\n"
    old2 = "        if cheap: units = units + sc\n"
    new2 = old2 + (
        "        CLR406 = re.compile(r'마감|떨이|처분|싸게|싼\\s*것|싼\\s*거|제일\\s*싼|저렴한|C\\s*등급?\\S*\\s*(도|라도)\\s*(괜찮|좋|상관|돼)')\n"
        "        if (not noc_on) and CLR406.search(text):\n"
        "            _seen = {}\n"
        "            for u in units + sc: _seen[str(u.get('unit'))] = u\n"
        "            cu = [u for u in _seen.values() if str(u.get('grade')).upper() == 'C' and _hit(u, text)]\n"
        "            cu.sort(key=lambda u: _left_h(u, now))\n"
        "            if cu:\n"
        "                rc = _f7(dict(a, _units=cu), kit, ns)\n"
        "                if isinstance(rc, dict) and rc.get('data'):\n"
        "                    rc['reply'] = '떨이(C등급, 기한 %d시간) 처분가입니다. ' % _left_h(cu[0], now) + str(rc.get('reply') or '')\n"
        "                    return rc\n")
    if old1 not in s or old2 not in s:
        return {'ok': False, 'err': 'anchor missing'}
    n = s.replace(old1, new1, 1).replace(old2, new2, 1)
    compile(n, 'x', 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'dry': True, 'len': len(n)}
    open('state/a2a_new_v11_bak406.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(n)
    import os
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}