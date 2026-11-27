import re
exec(open('state/a2a_new_v7.py', encoding='utf-8').read(), globals())
_f7 = _flow
_r7 = run
VEG = ('감자', '양파', '당근', '고구마', '마늘', '대파', '버섯', '호박', '오이', '배추')
FOOD = VEG + ('사과', '감귤', '망고', '바나나', '포도', '딸기', '복숭아', '고등어', '가자미', '갈치', '오징어', '연어', '두부', '우유', '두유', '계란', '김치', '쌀', '소고기', '돼지고기', '닭고기', '요거트')
NOT = ('전분', '가루', '칩', '스낵', '과자')

def _veg_ok(u, text):
    n = str(u.get('name') or '')
    c = str(u.get('category') or '')
    for w in VEG:
        if w in text and w in n and not any(x in text for x in NOT):
            if '야채' not in c and '채소' not in c:
                return False
    return True

def _miss(units, text, rep):
    names = ' '.join(str(u.get('name') or '') for u in units if _veg_ok(u, text))
    m = [w for w in FOOD if w in text and w not in names and w not in rep]
    return [w for w in m if not any(w != x and w in x for x in m)]

def _flow(a, kit, ns):
    text = str(a.get('text') or '')
    try:
        units = a['_units'] if '_units' in a else ns['st_inventory'](kit).get('units', [])
        if any(w in text for w in VEG):
            a = dict(a, _units=[u for u in units if _veg_ok(u, text)])
            units = a['_units']
    except Exception:
        units = []
    r = _f7(a, kit, ns)
    try:
        if not isinstance(r, dict) or r.get('defer'):
            return r
        rep = str(r.get('reply') or '')
        if rep.startswith('죄송합니다, 찾으시는'):
            tail = rep.split('있는 것:', 1)[1].strip() if '있는 것:' in rep else ''
            if re.search(r'전부|모두|다 살|다 주', text):
                r['reply'] = '앞서 드린 목록이 없어 어느 물건인지 모르겠습니다. 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.' + (' 있는 것: ' + tail if tail else '')
                r['state'] = 'input_required'
                return r
            miss = _miss(units, text, '')
            if miss:
                r['reply'] = '·'.join(miss[:4]) + '는 지금 없습니다(다음 입고 약 20분 뒤).' + (' 있는 것: ' + tail if tail else '')
            return r
        if r.get('data'):
            miss = _miss(units, text, rep)
            if miss:
                r['reply'] = rep + '\n' + '\n'.join('%s: 지금 없음' % w for w in miss[:4])
    except Exception:
        pass
    return r

def run(args, kit):
    return _r7(args, kit)
