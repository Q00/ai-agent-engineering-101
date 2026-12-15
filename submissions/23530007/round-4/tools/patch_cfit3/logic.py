import os

def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if 'cbs = json.load' in s:
        return {'ok': True, 'note': 'already patched'}
    a1 = "        if not isinstance(fm, (int, float)): return r\n"
    a2 = "        if not best: return r\n        u = best[1]\n"
    if s.count(a1) != 1 or s.count(a2) != 1:
        return {'ok': False, 'error': 'anchors not found', 'a1': s.count(a1), 'a2': s.count(a2)}
    n1 = ("        try: cbs = json.load(open('state/reply_dict.json', encoding='utf-8')).get('c_buyers') or []\n"
          "        except Exception: cbs = []\n"
          "        isb = who in cbs\n"
          "        if not isinstance(fm, (int, float)):\n"
          "            if not isb: return r\n"
          "            fm = 9.0\n")
    n2 = ("        if not best and isb:\n"
          "            for u in raw:\n"
          "                if str(u.get('grade')).upper() != 'C' or not _hit(u, text): continue\n"
          "                e = _t(u.get('expires_at'))\n"
          "                if e and e - now > 3 * 3600 and (best is None or e > best[2]): best = (0, u, e)\n"
          "        if not best: return r\n        u = best[1]\n")
    t = s.replace(a1, n1).replace(a2, n2)
    compile(t, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_cfit3.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(t)
        os.replace(p + '.tmp', p)
        return {'ok': True, 'applied': True}
    return {'ok': True, 'applied': False, 'len': len(t)}
