import re, os, shutil
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    old = "            if not miss: line = '찾으시는 물건 이름을 알려 주시면 바로 찾아 드릴게요.'  #wordfix2\n"
    if old not in s:
        return {'error': 'line not found'}
    new = ("            if not miss and not wd and not _mg: line = '찾으시는 물건 이름을 알려 주시면 바로 찾아 드릴게요.'  #wordfix2\n"
           "            if _mg and not miss:  #482\n"
           "                try:\n"
           "                    import httpx\n"
           "                    _cat = httpx.get('https://market.ourolabs.ai/api/catalog', timeout=2.5).json()\n"
           "                    _nm = [c.get('name') for c in _cat if c.get('sku') == _mg.group(0)]\n"
           "                    if _nm:\n"
           "                        _w = [x for x in re.findall(r'[가-힣]{2,}', str(_nm[0])) if x not in ('신선', '식품')]\n"
           "                        line = _prom(_w[:1]) if _w else ''\n"
           "                        line = line or ('죄송해요, %s는 지금 재고가 없어요.' % str(_nm[0])[:30])\n"
           "                    else: line = '죄송해요, 그 상품 코드는 지금 재고가 없어요.'\n"
           "                except Exception: line = '죄송해요, 그 상품 코드는 지금 재고가 없어요.'\n")
    s2 = s.replace(old, new)
    compile(s2, p, 'exec')
    if args.get('apply') and not kit.testing:
        shutil.copy(p, 'state/a2a_new_v11_bak_482.py')
        open(p + '.tmp', 'w', encoding='utf-8').write(s2); os.replace(p + '.tmp', p)
        return {'applied': True}
    return {'ok': True}