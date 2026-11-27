import re, os
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    src = open(p, encoding='utf-8').read()
    if 'c_shelf_h' in src:
        return {'ok': False, 'why': 'already'}
    old = "            e = _t(u.get('expires_at')); s = _t(u.get('supplied_at'))\n            if not e or not s or e <= s: continue\n            ratio = (e - now) / (e - s)\n"
    if old not in src:
        return {'ok': False, 'why': 'ratio block not found'}
    new = ("            e = _t(u.get('expires_at'))\n"
           "            try: sh = (json.load(open('state/reply_dict.json', encoding='utf-8')).get('c_shelf_h') or {}).get(u.get('sku'))\n"
           "            except Exception: sh = None\n"
           "            if not e or not isinstance(sh, (int, float)) or sh <= 0: continue\n"
           "            ratio = (e - now) / 3600.0 / sh\n")
    src2 = src.replace(old, new)
    lines = src2.split('\n')
    n = 0
    for i, l in enumerate(lines):
        if "r['reply'] = str(r.get('reply') or '') + '" in l and '(떨이)' in l and 'SKU' in l:
            ind = l[:len(l) - len(l.lstrip())]
            lines[i] = (ind + "hh = int((best[2] - now) / 3600); r['reply'] = str(r.get('reply') or '') + '\\n(떨이) %s C등급 %s원, 기한 %s 남음. 원하시면 \"떨이\"라고 해 주세요.' % (str(u.get('name'))[:20], format(p, ','), ('%d일' % (hh // 24)) if hh >= 48 else ('%d시간' % hh))")
            n += 1
    if n != 1:
        return {'ok': False, 'why': 'reply line count %d' % n}
    src2 = '\n'.join(lines)
    compile(src2, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_cfit2.py', 'w', encoding='utf-8').write(src)
        open(p + '.tmp', 'w', encoding='utf-8').write(src2)
        os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': bool(args.get('apply')) and not kit.testing}