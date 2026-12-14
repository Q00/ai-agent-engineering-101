import os

OLD = "        return {'reply': '죄송해요, 찾으시는 물건은 지금 저희 가게에 없어요. 다른 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.', 'state': 'input_required'}\n"
NEW = "        _w = _nc_word(text, kit)\n        if _w:\n            return {'reply': '죄송해요, %s는 이 시장 도매 목록에 없는 품목이라 저희뿐 아니라 다른 가게에서도 구하기 어려우실 거예요.' % _w, 'state': 'input_required'}\n" + OLD
HELP = '''

def _nc_word(text, kit):
    try:
        import re, time, httpx
        p = 'state/a2a_catnames.txt'
        txt = ''
        try:
            if time.time() - os.path.getmtime(p) < 21600:
                txt = open(p, encoding='utf-8').read()
        except Exception:
            txt = ''
        if not txt:
            rows = httpx.get(kit.market + '/api/catalog', timeout=8).json()
            txt = chr(10).join(str(x.get('name')) + ' ' + str(x.get('category')) for x in rows)
            open(p + '.tmp', 'w', encoding='utf-8').write(txt)
            os.replace(p + '.tmp', p)
        if len(txt) < 1000:
            return ''
        miss = []
        for w in re.findall(r'[가-힣]{2,}', text):
            for suf in ('이랑', '하고', '이나', '은', '는', '이', '가', '을', '를', '도', '나', '랑', '과', '와'):
                if w.endswith(suf) and len(w) - len(suf) >= 2:
                    w = w[:-len(suf)]
                    break
            if w in ('있나요', '주세요', '있어요', '혹시', '안녕하세요', '필요해요'):
                continue
            if w not in txt and w[:2] not in txt:
                miss.append(w)
        return miss[0] if len(miss) == 1 else ''
    except Exception:
        return ''
'''

def run(args, kit):
    f = 'state/a2a_new_base.py'
    s = open(f, encoding='utf-8').read()
    if '_nc_word(' in s:
        return {'ok': True, 'already': True}
    if s.count(OLD) != 1:
        return {'ok': False, 'err': 'anchor', 'n': s.count(OLD)}
    n = s.replace(OLD, NEW, 1) + HELP
    compile(n, f, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_base_bak_nocat2.py', 'w', encoding='utf-8').write(s)
        open(f + '.tmp', 'w', encoding='utf-8').write(n)
        os.replace(f + '.tmp', f)
    return {'ok': True, 'applied': bool(args.get('apply')) and not kit.testing}
