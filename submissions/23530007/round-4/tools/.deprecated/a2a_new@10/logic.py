import re, json, os, time
exec(open('state/a2a_new_v7.py', encoding='utf-8').read(), globals())
_f7 = _flow
_r7 = run
VEG = ('감자', '양파', '당근', '고구마', '마늘', '대파', '버섯', '호박', '오이', '배추')
FOOD = VEG + ('사과', '감귤', '망고', '바나나', '포도', '딸기', '복숭아', '고등어', '가자미', '갈치', '오징어', '연어', '두부', '우유', '두유', '계란', '김치', '쌀', '소고기', '돼지고기', '닭고기', '요거트')
NOT = ('전분', '가루', '칩', '스낵', '과자')
STOP = ('국내산', '국산', '무항생제', '프리미엄', '신선', '대용량', '소포장', '상등급')
NOC = re.compile(r'C\s*등급\S*\s*(은|는)?\s*(안|말고|빼|싫|제외)|A\s*[·,/와]?\s*B\s*(등급)?\s*만|C\s*(는|은)?\s*(안|말고|빼)')
CHEAP = re.compile(r'마감|떨이|싼\s*것|싼거|제일\s*싼|저렴한\s*것')

def _veg_ok(u, text):
    n = str(u.get('name') or ''); c = str(u.get('category') or '')
    for w in VEG:
        if w in text and w in n and not any(x in text for x in NOT):
            if '야채' not in c and '채소' not in c:
                return False
    return True

def _miss(units, text, rep):
    names = ' '.join(str(u.get('name') or '') for u in units if _veg_ok(u, text))
    m = [w for w in FOOD if w in text and w not in names and w not in rep]
    return [w for w in m if not any(w != x and w in x for x in m)]

def _hit(u, text):
    if u.get('sku') and u['sku'] in text: return True
    for w in re.split(r'[\s\[\]()/,·]+', str(u.get('name') or '')):
        w = re.sub(r'[0-9a-zA-Z.]+', '', w)
        if len(w) >= 2 and w not in STOP and w in text: return True
    return False

def _left_h(u, now):
    try: return max(0, int((_t(u['expires_at']) - now) / 3600))
    except Exception: return 0

def _noc(a, kit, who, on, now):
    if '_noc' in a: return bool(a['_noc']) or on
    p = 'state/a2a_noc.json'
    try: d = json.load(open(p, encoding='utf-8')); d = d if isinstance(d, dict) else {}
    except Exception: d = {}
    if on and not kit.testing:
        d = {k: v for k, v in d.items() if isinstance(v, (int, float)) and now - v < 1800}
        d[who] = now
        try: json.dump(d, open(p + '.tmp', 'w', encoding='utf-8')); os.replace(p + '.tmp', p)
        except Exception: pass
    v = d.get(who)
    return on or (isinstance(v, (int, float)) and now - v < 1800)

def _flow(a, kit, ns):
    text = str(a.get('text') or ''); now = time.time(); mins = 20
    who = str(a.get('claimed_from') or '')
    stale = ns.get('st_stale') or (lambda u, n=None: False)
    try:
        if '_units' in a:
            raw = a['_units']
            units = [u for u in raw if not stale(u, now)]
            sc = [u for u in raw if stale(u, now) and str(u.get('grade')).upper() == 'C']
        else:
            inv = ns['st_inventory'](kit); units = inv.get('units', []); sc = inv.get('stale_c', []) or []
            try: mins = max(1, int((_t((inv.get('restock') or {}).get('opens_at')) - now) / 60) + 1)
            except Exception: pass
        if _noc(a, kit, who, bool(NOC.search(text)), now):
            units = [u for u in units if str(u.get('grade')).upper() != 'C']; sc = []
        cheap = bool(CHEAP.search(text)) and bool(sc)
        if cheap: units = units + sc
        if any(w in text for w in VEG): units = [u for u in units if _veg_ok(u, text)]
        a = dict(a, _units=units)
    except Exception:
        units = []; sc = []; cheap = False
    r = _f7(a, kit, ns)
    try:
        if not isinstance(r, dict) or r.get('defer'): return r
        rep = str(r.get('reply') or '')
        if cheap and r.get('data'):
            ds = json.dumps(r['data'], ensure_ascii=False)
            got = [u for u in sc if (u.get('unit') and u['unit'] in ds) or (u.get('sku') and u['sku'] in ds and str(u.get('grade')).upper() == 'C')]
            if got:
                r['reply'] = '마감 할인·기한 %d시간 상품입니다. ' % min(_left_h(u, now) for u in got) + rep
            return r
        hc = [u for u in sc if _hit(u, text)]
        vis = [u for u in units if _hit(u, text)]
        if hc and not vis:
            line = '지금은 기한 짧은 것뿐이라 다음 입고(약 %d분 뒤)에 신선한 걸로 드릴게요.' % mins
            cats = set(str(u.get('category')) for u in hc)
            alt = [u for u in units if str(u.get('category')) in cats and str(u.get('grade')).upper() in ('A', 'B')]
            if alt:
                r2 = _f7(dict(a, text=alt[0]['sku']), kit, ns)
                if isinstance(r2, dict) and r2.get('data'):
                    r2['reply'] = line + ' 같은 종류로는 이것이 있습니다. ' + str(r2.get('reply') or '')
                    return r2
            return {'reply': line, 'state': 'input_required'}
        if rep.startswith('죄송합니다, 찾으시는'):
            tail = rep.split('있는 것:', 1)[1].strip() if '있는 것:' in rep else ''
            if re.search(r'전부|모두|다 살|다 주', text):
                r['reply'] = '앞서 드린 목록이 없어 어느 물건인지 모르겠습니다. 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.' + (' 있는 것: ' + tail if tail else '')
                r['state'] = 'input_required'; return r
            miss = _miss(units, text, '')
            if miss:
                r['reply'] = '·'.join(miss[:4]) + '는 지금 없습니다(다음 입고 약 %d분 뒤).' % mins + (' 있는 것: ' + tail if tail else '')
            return r
        if r.get('data'):
            miss = _miss(units, text, rep)
            if miss: r['reply'] = rep + '\n' + '\n'.join('%s: 지금 없음' % w for w in miss[:4])
    except Exception:
        pass
    return r

def run(args, kit):
    return _r7(args, kit)
