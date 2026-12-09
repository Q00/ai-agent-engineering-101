import re, json, os, time
exec(open('state/a2a_new_v7.py', encoding='utf-8').read(), globals())
_f7 = _flow
_r7 = run
VEG = ('감자', '양파', '당근', '고구마', '마늘', '대파', '버섯', '호박', '오이', '배추')
FOOD = VEG + ('사과', '감귤', '망고', '바나나', '포도', '딸기', '복숭아', '고등어', '가자미', '갈치', '오징어', '연어', '두부', '우유', '두유', '계란', '김치', '쌀', '소고기', '돼지고기', '닭고기', '요거트')
NOT = ('전분', '가루', '칩', '스낵', '과자')
STOP = ('국내산', '국산', '무항생제', '프리미엄', '신선', '대용량', '소포장', '상등급')
NOC = re.compile(r'C\s*등급\S*\s*(은|는)?\s*(안|말고|빼|싫|제외)|A\s*[·,/와]?\s*B\s*(등급)?\s*만|C\s*(는|은)?\s*(안|말고|빼)|C\s*(라|라서|이라|여서)?\s*안\s*(살|사)|A\s*(나|이나|랑|와|,|/|·)\s*B|B\s*등급\s*이상')  # p_noc
CHEAP = re.compile(r'마감|떨이|싼\s*것|싼거|제일\s*싼|저렴한\s*것')
SIMRE = re.compile(r'\(비슷한 것\)\s*(.+?)\s*\(SKU G[0-9a-f]{8}\)\s*([ABC])등급.*?([\d,]+)원')
MSL = re.compile(r'([가-힣A-Za-z0-9]{1,14})\s*:\s*지금 없음(,\s*다음 입고\(약 \d+분 뒤\))?,?')

def _veg_ok(u, text):
    n = str(u.get('name') or ''); c = str(u.get('category') or '')
    for w in VEG:
        if any(w in tk and tk != w and (tk in n or re.sub(r'(은|는|이|가|을|를|도|만|이나|나|랑|과|와)$', '', tk) in n) for tk in re.findall(r'[가-힣]+', text)): continue
        if w in text and w in n and not any(x in text for x in NOT):
            if '야채' not in c and '채소' not in c:
                return False
    return True

def _miss(units, text, rep, ds=None):
    names = ' '.join(str(u.get('name') or '') for u in units if _veg_ok(u, text) and (ds is None or (u.get('sku') and str(u.get('sku')) in ds)))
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

def _mline(miss, mins):
    bad = {'집', '남은', '오늘', '지금', '내일', '이번'}
    try:
        d = json.load(open('state/reply_dict.json', encoding='utf-8'))
        bad |= set(str(x) for x in (d.get('not_product_words') or []))
    except Exception: pass
    try:
        d = json.load(open('state/aliases.json', encoding='utf-8'))
        m = d.get('modifiers') if isinstance(d, dict) else None
        bad |= set(str(x) for x in (m.keys() if isinstance(m, dict) else (m or [])))
    except Exception: pass
    miss = [p for x in miss for p in re.split(r'[·/, ]+', str(x)) if p]
    ok = [w for w in miss if not _npw(w) and len(w) >= 2 and not re.search(r'\d', w) and w not in bad and not re.search(r'(원|일|시간|개)$', w)]
    if not ok: return ''
    _j = ok[:4][-1] if ok else ''
    _p = '은' if _j and 0xAC00 <= ord(_j[-1]) <= 0xD7A3 and (ord(_j[-1]) - 0xAC00) % 28 else '는'
    return _prom(ok[:4]) or ('죄송해요, ' + '·'.join(ok[:4]) + _p + ' 저희가 들여오지 않는 물건이에요.')

def _prom(ws):
    try:
        import httpx
        o = json.load(open('state/draw_order.json', encoding='utf-8')).get('order') or []
        hit = None
        for w in ws:
            w = str(w)
            for e in o:
                if len(w) >= 2 and w in str(e.get('name')):
                    hit = (w, e); break
            if hit: break
        if not hit:
            try:
                cat = httpx.get('https://market.ourolabs.ai/api/catalog', timeout=2.5).json()
                cand = {}
                for w in ws:
                    w = str(w)
                    if len(w) < 2: continue
                    for c in cat:
                        if w in str(c.get('name')): cand.setdefault(c.get('sku'), (w, c))
                if cand:
                    cnt = {}
                    try:
                        lg = httpx.get('https://market.ourolabs.ai/api/ledger?after=-500', timeout=2.5).json()
                        for x in lg:
                            d = x.get('data') or {}
                            if x.get('kind') == 'settle' and d.get('sku') in cand: cnt[d.get('sku')] = cnt.get(d.get('sku'), 0) + 1
                    except Exception: pass
                    b = max(cand, key=lambda k: cnt.get(k, 0))
                    hit = (cand[b][0], {'sku': b, 'name': cand[b][1].get('name')})
            except Exception: hit = None
        if not hit: return ''
        n = 23
        try:
            r = httpx.get('https://market.ourolabs.ai/api/restock', timeout=1.5).json()
            n = max(0, int((float(r.get('opens_at')) - time.time()) // 60)) + 3
        except Exception: pass
        who = str(globals().get('_WHO') or ''); sku = hit[1].get('sku')
        try:
            _cj514 = json.load(open('state/carry.json', encoding='utf-8'))
            _sk514 = _cj514.get('skus')
            if isinstance(_sk514, list) and time.time() - float(_cj514.get('at')) <= 21600 and sku not in _sk514:
                _w514 = str(hit[0])
                _q514 = chr(51008) if 0xAC00 <= ord(_w514[-1]) <= 0xD7A3 and (ord(_w514[-1]) - 0xAC00) % 28 else chr(45716)
                return '죄송해요, ' + _w514 + _q514 + ' 저희가 들여오지 않는 물건이에요.'
        except Exception:
            pass
        if who and not re.match(r'(시뮬|추적|말투)', who):
            seen = False
            try:
                for l in open('state/promise_log.jsonl', encoding='utf-8').read().splitlines()[-500:]:
                    x = json.loads(l)
                    if x.get('who') == who and x.get('sku') == sku and time.time() - float(x.get('t', 0)) < 10800: seen = True
            except Exception: pass
            if not seen:
                open('state/promise_log.jsonl', 'a', encoding='utf-8').write(json.dumps({'t': int(time.time()), 'who': who, 'sku': sku}, ensure_ascii=False) + chr(10))
        w = hit[0]
        try:
            _wait2 = 1
            import httpx as _hx
            _cat = {c.get('sku'): c for c in _hx.get('https://market.ourolabs.ai/api/catalog', timeout=2.5).json()}
            _c = _cat.get(sku) or {}
            _sk = json.load(open('state/promises.json', encoding='utf-8')).get('skus') or []
            if (_c.get('kind') != 'food' or float(_c.get('list_price') or 0) > 15000) and sku not in _sk:
                _pp = '은' if 0xAC00 <= ord(w[-1]) <= 0xD7A3 and (ord(w[-1]) - 0xAC00) % 28 else '는'
                return '죄송해요, %s%s 지금 없어요. 자주 찾는 물건이 아니라 바로 들여오기는 어려워요.' % (w, _pp)
        except Exception:
            pass
        p = '은' if 0xAC00 <= ord(w[-1]) <= 0xD7A3 and (ord(w[-1]) - 0xAC00) % 28 else '는'
        return '죄송해요, %s%s 지금 없어요. 다음 매입 때(약 %d분 뒤) A·B로 들여 둘게요. 그때 다시 오시면 3%% 더 깎아 드릴게요.' % (w, p, n)
    except Exception:
        return ''

def _flow(a, kit, ns):
    a = dict(a); a['text'] = str(a.get('text') or '').replace('모던하우스', '').replace('모던 하우스', '')
    text = str(a.get('text') or ''); now = time.time(); mins = 20
    global _WHO
    _WHO = str(a.get('claimed_from') or '')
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
        noc_on = _noc(a, kit, who, bool(NOC.search(text)), now)
        if noc_on or not re.search(r'마감|떨이|처분|싸게|싼\s*것|싼\s*거|제일\s*싼|저렴한|C\s*등급?\S*\s*(도|라도)\s*(괜찮|좋|상관|돼)', text):
            units = [u for u in units if str(u.get('grade')).upper() != 'C' or _ricec(u, now, text)]; sc = []
        cheap = bool(CHEAP.search(text)) and bool(sc)
        if cheap:
            sc = [u for u in sc if _left_h(u, now) >= 6]
            cheap = bool(sc)
        if cheap: units = units + sc
        CLR406 = re.compile(r'마감|떨이|처분|싸게|싼\s*것|싼\s*거|제일\s*싼|저렴한|C\s*등급?\S*\s*(도|라도)\s*(괜찮|좋|상관|돼)')
        if (not noc_on) and CLR406.search(text):
            _seen = {}
            for u in units + sc: _seen[str(u.get('unit'))] = u
            cu = [u for u in _seen.values() if str(u.get('grade')).upper() == 'C' and _hit(u, text) and _left_h(u, now) >= 6]
            cu.sort(key=lambda u: _left_h(u, now))
            if cu:
                rc = _f7(dict(a, _units=cu), kit, ns)
                if isinstance(rc, dict) and rc.get('data'):
                    rc['reply'] = '떨이(C등급) 처분가입니다. ' + str(rc.get('reply') or '')
                    return rc
        if any(w in text for w in VEG): units = [u for u in units if _veg_ok(u, text)]
        if noc_on:
            text = re.sub(r'C\s*(등급)?\S*?\s*(은|는|라|도)?\s*(안|말고|빼|싫|제외)\S*', ' ', text).strip() or text
            a = dict(a, text=text)
        a = dict(a, _units=units)
    except Exception:
        units = []; sc = []; cheap = False
    try:
        _nm = [w for w in re.findall(r'[가-힣]*나물', text) if len(w) > 2]
        if _nm and not any(_nm[0] in str(u.get('name')) for u in units):
            return {'reply': '죄송해요, %s는 지금 저희 가게에 없어요.' % _nm[0], 'state': 'input_required'}
    except Exception: pass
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
            line = '지금은 기한 짧은 것뿐이라 신선한 것은 없어요.'
            cats = set(str(u.get('category')) for u in hc)
            alt = [u for u in units if str(u.get('category')) in cats and str(u.get('grade')).upper() in ('A', 'B')]
            if alt:
                r2 = _f7(dict(a, text=alt[0]['sku']), kit, ns)
                if isinstance(r2, dict) and r2.get('data'):
                    r2['reply'] = line + ' 같은 종류로는 이것이 있습니다. ' + str(r2.get('reply') or '')
                    return r2
            return {'reply': line, 'state': 'input_required'}
        if rep.startswith('죄송합니다, 찾으시는') or rep.startswith('죄송해요, 찾으시는'):
            if _greet(text):
                return {'reply': '안녕하세요! 찾으시는 물건을 말씀해 주시면 바로 알려 드릴게요.', 'state': 'input_required'}
            if re.search(r'전부|모두|다 살|다 주|\d+\s*번', text):
                r['reply'] = '앞서 드린 목록이 없어 어느 물건인지 모르겠습니다. 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.'
                r['state'] = 'input_required'; return r
            _mg = re.search(r'G[0-9a-fA-F]{8}', text)  #wordfix
            if _mg:
                try:
                    _rg = _f7(dict(a, text=_mg.group(0)), kit, ns)
                    if isinstance(_rg, dict) and _rg.get('data'): return _rg
                except Exception: pass
            _tw = set(re.sub(r'(은|는|이|가|을|를|도|이나|나|와|과|랑)$', '', w) for w in re.findall(r'[가-힣]{2,}', text))
            for _u in units:
                if str(_u.get('grade')).upper() not in ('A', 'B'): continue
                _ks = [k for k in re.findall(r'[가-힣]{2,}', str(_u.get('name')) + ' ' + str(_u.get('category'))) if k not in ('신선', '식품')]
                if any(k in _tw for k in _ks):
                    try:
                        _r3 = _f7(dict(a, text=_u['sku']), kit, ns)
                        if isinstance(_r3, dict) and _r3.get('data'): return _r3
                    except Exception: pass
                    break
            miss = _miss(units, text, '', '')
            line = _mline(miss, mins) if miss else ''
            wd = ''
            for w in re.findall(r'[가-힣]{2,}', text):
                if not re.match(r'(있|없|혹시|주세|찾|사고|얼마|가격|마실|오후|사장|현재|처음|어제|오늘|며칠|먹을|안녕|감사|저희|제가|우리|아까|예전)', w) and not _npw(w) and not w.startswith(('게시','올리','포럼')):
                    wd = re.sub(r'(은|는|이|가|을|를|도|이나|나)$', '', w) if len(w) > 2 else w; break
            wd = _catword494(text) or wd  #494
            if wd and not miss: line = ''
            if not line and wd:
                line = _prom([wd]) or ('죄송해요, %s는 저희가 들여오지 않는 물건이에요.' % wd)
            line = line or '죄송해요, 그 물건은 저희가 들여오지 않는 물건이에요.'
            _nc = bool(miss) and bool(wd) and _nocat(wd, kit)
            if _nc:
                line = '죄송해요, %s는 이 시장 도매 목록에 없는 품목이라 저희뿐 아니라 다른 가게에서도 구하기 어려우실 거예요.' % wd
            if not miss and not wd and not _mg: line = '찾으시는 물건 이름을 알려 주시면 바로 찾아 드릴게요.'  #wordfix2
            if _mg and not miss:  #482
                try:
                    import httpx
                    _cat = httpx.get('https://market.ourolabs.ai/api/catalog', timeout=2.5).json()
                    _nm = [c.get('name') for c in _cat if c.get('sku') == _mg.group(0)]
                    if _nm:
                        _w = [x for x in re.findall(r'[가-힣]{2,}', str(_nm[0])) if x not in ('신선', '식품')]
                        line = _prom(_w[:1]) if _w else ''
                        line = line or ('죄송해요, %s는 지금 재고가 없어요.' % str(_nm[0])[:30])
                    else: line = '죄송해요, 그 상품 코드는 지금 재고가 없어요.'
                except Exception: line = '죄송해요, 그 상품 코드는 지금 재고가 없어요.'
            kmap = {'망고': '과일', '딸기': '과일', '바나나': '과일', '포도': '과일', '세제': '세제', '샴푸': '세제', '비누': '세제'}
            keys = [v for k, v in kmap.items() if k in text] + ([wd] if wd else [])
            alt = _samecat(units, keys, kit)
            r2 = None
            if _nc: alt = []
            if False and alt and not re.search(r'권하지|없으면 없|없다고', text):
                try: r2 = _f7(dict(a, text=alt[0]['sku']), kit, ns)
                except Exception: r2 = None
            if isinstance(r2, dict) and r2.get('data') and wd and wd in str(alt[0].get('name') or ''):
                return r2
            if isinstance(r2, dict) and r2.get('data'):
                d = r2['data']
                r2['reply'] = line + '\n(비슷한 것) %s (SKU %s) %s등급 %s원' % (d.get('name'), d.get('sku'), d.get('grade'), d.get('price'))
                return r2
            r['reply'] = line; r['state'] = 'input_required'; r.pop('data', None)
            return r
        if r.get('data') and '같은 종류로 이것이' in str(r.get('reply') or ''):  #472d
            _h = str(r.get('reply')).split('찾으시는 건 지금 없지만')[0].strip()
            if _h.startswith('죄송해요'):
                return {'reply': _h, 'state': 'input_required'}
        if r.get('data'):
            found = [m.group(1) for m in MSL.finditer(rep) if m.group(1) in text and not any(m.group(1) in str(u.get('name') or '') for u in units)]
            rep = re.sub(r'\n{2,}', '\n', MSL.sub('', rep)).strip()
            miss = found + [w for w in _miss(units, text, rep, json.dumps(r.get('data'), ensure_ascii=False)) if w not in found]
            if miss:
                rows = re.findall(r'(?m)^\d+번 .*', rep) or [rep.split('\n')[0]]
                if all('비슷한' in x for x in rows):
                    sims = []
                    for x in rows[:3]:
                        m = SIMRE.search(x)
                        if m: sims.append('%s(%s등급 %s원)' % (m.group(1)[:14].strip(), m.group(2), m.group(3)))
                    s2 = '원하시는 다른 품목을 말씀해 주세요.'
                    return {'reply': (_mline(miss, mins) + '\n' + s2).strip(), 'state': 'input_required'}
                r['reply'] = (_mline(miss, mins) + '\n' + rep).strip()
    except Exception:
        pass
    return r

def run(args, kit):
    return _r7(args, kit)

# --- p389
_flow_p389 = _flow
def _flow(a, kit, ns):
    text = str(a.get('text') or '')
    if re.search(r'인증서|grade|null', text, re.I) and not re.search(r'G[0-9a-f]{8}', text):
        return {'reply': '주문서(결제서)에는 상품명·SKU·등급·가격이 함께 적히고, 등급은 지금 재고 기준입니다. 식품은 남은 기한도 말씀드립니다. 어떤 품목인지 알려주시면 등급을 확인해 바로 주문서를 드리겠습니다.', 'state': 'input_required'}
    r = _flow_p389(a, kit, ns)
    try:
        rep = str(r.get('reply') or '') if isinstance(r, dict) else ''
        m = re.match(r'([^\n]*?는 (?:지금 없습니다\(다음 입고 약 \d+분 뒤\)|지금 없어요\. 약 \d+분 뒤 입고되면 신선한 걸로 챙겨 드릴게요|지금 저희 가게에 없어요|지금 없어요\. 다음 입고\(약 \d+분 뒤\)에 A·B급으로 들여놓을게요\. 그때 오시면 먼저 챙겨 드릴게요)\.)', rep)
        rows = re.findall(r'(?m)^\d+[)번].*', rep)
        if m and rows:
            miss = [w for w in FOOD if w in text and w in m.group(1)]
            rest = text
            for w in miss: rest = rest.replace(w, ' ')
            toks = [t for t in re.findall(r'[가-힣]{2,}', rest) if not re.search(r'있|주세|하나|좀|얼마|사고|싶|맞|있나', t)]
            if miss and not any((t[i:i+2] in x) for t in toks for i in range(len(t)-1) for x in rows):
                return {'reply': m.group(1) + ' 다른 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.', 'state': 'input_required'}
    except Exception:
        pass
    return r


_FLOW_PRE_CFIT = _flow
def _flow(a, kit, ns):
    r = _FLOW_PRE_CFIT(a, kit, ns)
    try:
        if not isinstance(r, dict) or r.get('defer') or not r.get('data'): return r
        text = str(a.get('text') or ''); who = str(a.get('claimed_from') or ''); now = time.time()
        if NOC.search(text) or CLR406_CF.search(text) or '떨이' in text: return r
        try: cf = json.load(open('state/reply_dict.json', encoding='utf-8')).get('c_fit') or {}
        except Exception: cf = {}
        fm = cf.get(who)
        try: cbs = json.load(open('state/reply_dict.json', encoding='utf-8')).get('c_buyers') or []
        except Exception: cbs = []
        isb = who in cbs
        if not isinstance(fm, (int, float)):
            if not isb: return r
            fm = 9.0
        if '_units' in a: raw = a['_units']
        else:
            inv = ns['st_inventory'](kit); raw = list(inv.get('units', [])) + list(inv.get('stale_c', []) or [])
        best = None
        for u in raw:
            if str(u.get('grade')).upper() != 'C' or not _hit(u, text): continue
            e = _t(u.get('expires_at'))
            try: _rd = json.load(open('state/reply_dict.json', encoding='utf-8')); sh = (_rd.get('c_shelf_h') or {}).get(u.get('sku')) or (_rd.get('c_shelf_h_all') or {}).get(u.get('sku'))
            except Exception: sh = None
            if not e or not isinstance(sh, (int, float)) or sh <= 0: continue
            ratio = (e - now) / 3600.0 / sh
            if ratio >= fm and e - now > 6 * 3600 and (best is None or ratio > best[0]): best = (ratio, u, e)
        if not best and isb:
            for u in raw:
                if str(u.get('grade')).upper() != 'C' or not _hit(u, text): continue
                e = _t(u.get('expires_at'))
                if e and e - now > 6 * 3600 and (best is None or e > best[2]): best = (0, u, e)
        if not best: return r
        u = best[1]
        try: P = json.load(open('ops/params.json', encoding='utf-8'))
        except Exception: P = {}
        q = ns['pr_quote'](u, {}, 0, P, now)
        p = int(q.get('price') or 0)
        if p <= 0: return r
        hh = int((best[2] - now) / 3600); r['reply'] = str(r.get('reply') or '') + '\n(떨이) %s C등급 %s원, 기한 %s 남음. 원하시면 "떨이"라고 해 주세요.' % (str(u.get('name'))[:20], format(p, ','), ('%d일' % (hh // 24)) if hh >= 48 else ('%d시간' % hh))
    except Exception:
        pass
    return r
CLR406_CF = re.compile(r'마감|떨이|처분|싸게|싼\\s*것|싼\\s*거|제일\\s*싼|저렴한')


if '_t' not in globals():
    def _t(x):
        import datetime as _dt
        try:
            if x is None or x == '': return None
            if isinstance(x, (int, float)): return float(x)
            s = str(x).strip()
            if re.match(r'^\d+(\.\d+)?$', s): return float(s)
            return _dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
        except Exception:
            return None


def _ricec(u, now=None, text=None):
    try:
        import json as _j, time as _tm
        now = now or _tm.time()
        P = _j.load(open('ops/params.json', encoding='utf-8'))
        cs = (P.get('clear') or {}).get('c_sell_sku') or {}
        if not isinstance(cs, dict) or str(u.get('sku')) not in cs: return False
        if str(u.get('grade')).upper() != 'C': return False
        try: mh = float(cs.get('min_left_h', 120))
        except Exception: mh = 120.0
        e = _t(u.get('expires_at'))
        if e is None: return _ask541(u, text, P)
        try:
            ct = _t(((P.get('endgame') or {}).get('close_ts')))
            if ct: e = min(e, ct)
        except Exception: pass
        return (e - now) / 3600.0 >= mh
    except Exception:
        return False


NPW = {'설치','설치비','배송','배송비','보증','보증기간','반품','교환','모델','모델명','용량','연식','에너지효율','효율','알겠습니다','제가','아까','저는','확인','포함','여부','제품','새제품','정확한','최종','게시글','포럼','정식','발행','기존','작동','영수증','결제','주문서','서명','인증서','등급','기한','소비기한','유통기한','말씀','말씀드린'}
NPP = ('알겠','제가','아까','보증','배송','설치','반품','모델','연식','용량','에너지','말씀','서명','결제')
def _npw(w):
    w = str(w).strip()
    s = re.sub(r'(이랑|이나|은|는|이|가|을|를|도|와|과|랑|나|요|에)$', '', w) if len(w) > 2 else w
    if s in NPW or w in NPW or s.startswith(NPP) or w.startswith(NPP): return True
    return bool(re.search(r'(니다|어요|아요|세요|드린|드려|는데|해서|하고|했고|했어)$', w))


def _nocat(w, kit):
    try:
        import time, httpx
        p = 'state/a2a_catnames.txt'
        txt = ''
        try:
            if time.time() - os.path.getmtime(p) < 21600:
                txt = open(p, encoding='utf-8').read()
        except Exception:
            txt = ''
        if not txt:
            rows = httpx.get(kit.market + '/api/catalog', timeout=8).json()
            txt = '\n'.join(str(x.get('name')) + ' ' + str(x.get('category')) for x in rows)
            try:
                open(p + '.tmp', 'w', encoding='utf-8').write(txt)
                os.replace(p + '.tmp', p)
            except Exception:
                pass
        return bool(w) and len(txt) > 1000 and w not in txt
    except Exception:
        return False

_CATC = {}
def _samecat(units, keys, kit):
    import httpx
    try:
        if not _CATC.get('rows'):
            _CATC['rows'] = httpx.get(kit.market + '/api/catalog', timeout=3).json()
        cats = set()
        for k in keys:
            if k and len(k) >= 2:
                for c in _CATC['rows']:
                    if k in str(c.get('name')):
                        cats.add(str(c.get('category')))
        return [u for u in units if str(u.get('grade')).upper() in ('A', 'B') and str(u.get('category')) in cats]
    except Exception:
        return []


def _greet(text):
    import re as _r
    t = str(text or '')
    for w in ['안녕하세요','안녕하십니까','안녕','감사합니다','감사해요','감사드립니다','고맙습니다','고마워요','고마워','알겠습니다','알겠어요','좋아요','좋습니다','수고하세요','수고','괜찮아요','반갑습니다','잘 부탁드립니다','부탁드립니다','그래요','오케이','네네','네','예','넵','아']:
        t = t.replace(w, ' ')
    t = _r.sub(r'[^가-힣A-Za-z0-9]', '', t)
    t = _r.sub(r'(요|니다|이요|하세요)+$', '', t)
    return len(t) < 2


_FLOW_PRE_472E = _flow  #472e
def _flow(a, kit, ns):
    r = _FLOW_PRE_472E(a, kit, ns)
    try:
        rep = str(r.get('reply') or '') if isinstance(r, dict) else ''
        if rep.startswith('죄송해요') and '같은 종류로 이것이' in rep:
            h = rep.split('처음 뵙겠습니다')[0].split('찾으시는 건 지금 없지만')[0].strip()
            return {'reply': h, 'state': 'input_required'}
    except Exception:
        pass
    return r

def _catword494(text):
    try:
        import httpx
        cat = httpx.get('https://market.ourolabs.ai/api/catalog', timeout=2.5).json()
        toks = set()
        for c in cat:
            for t in re.findall(r'[가-힣]{2,}', str(c.get('name'))): toks.add(t)
        for w in re.findall(r'[가-힣]{2,}', text):
            for x in (w, re.sub(r'(은|는|이|가|을|를|도|이나|나|랑|과|와)$', '', w)):
                if len(x) >= 2 and x in toks and not _npw(x) and not x.startswith(('마실','오후','사장','현재','처음','어제','며칠','먹을')): return x
    except Exception: pass
    return ''


def _ask541(u, text, P):
    try:
        co = (P.get('clear') or {}).get('c_out') or {}
        if not co.get('on') or not text: return False
        ws = (co.get('ask_words') or {}).get(str(u.get('sku'))) or []
        for w in ws:
            i = 0
            while True:
                j = text.find(w, i)
                if j < 0: break
                aft = text[j + len(w):j + len(w) + 8].lstrip()
                if aft[:1] in ('은', '는', '이', '가', '을', '를', '도', '랑', '나', '은', '만'): aft = aft[1:].lstrip()
                if not aft.startswith(('말고', '빼고', '필요 없', '필요없', '아니')): return True
                i = j + len(w)
        return False
    except Exception:
        return False


_FLOW_PRE_551 = _flow  #551
def _flow(a, kit, ns):
    try:
        text = str(a.get('text') or ''); now = time.time()
        if re.search(r'C\s*등급|C\s*급|떨이|처분|1원', text) and not NOC.search(text):
            P = json.load(open('ops/params.json', encoding='utf-8'))
            if ((P.get('clear') or {}).get('c_out') or {}).get('on'):
                if '_units' in a:
                    allu = list(a['_units'])
                else:
                    inv = ns['st_inventory'](kit); allu = list(inv.get('units', [])) + list(inv.get('stale_c', []) or [])
                if not any(_hit(u, text) for u in allu):
                    seen = {}
                    for u in allu:
                        if str(u.get('grade')).upper() == 'C' and str(u.get('sku')) not in seen:
                            seen[str(u.get('sku'))] = u
                    cu = [seen[k] for k in sorted(seen)]
                    if cu:
                        s = int(now / 1800) % len(cu)
                        sel = (cu[s:] + cu[:s])[:8]
                        rc = _list551(a, kit, ns, sel, now)
                        if isinstance(rc, dict) and rc.get('data'):
                            if len(cu) > 8:
                                rc['reply'] = str(rc.get('reply') or '') + '\n이 밖에 C등급 %d가지가 더 있어요. 이름을 말씀해 주시면 바로 드려요.' % (len(cu) - 8)
                            return rc
    except Exception:
        pass
    return _FLOW_PRE_551(a, kit, ns)


def _list551(a, kit, ns, sel, now):
    try:
        import uuid
        who = str(a.get('claimed_from') or '')
        P = ns['st_params']()
        shelf = a['_shelf'] if '_shelf' in a else ns['st_shelf'](kit)
        lines = []; lst = []; first = None
        for u in sel:
            q = ns['pr_quote'](u, shelf, 0, P, now)
            p = int(q.get('price') or 0)
            if p <= 0:
                continue
            e = _t(u.get('expires_at'))
            if e:
                hh = int((e - now) / 3600)
                left = '기한 ' + (('%d일' % (hh // 24)) if hh >= 48 else ('%d시간' % max(hh, 0)))
            else:
                left = '보증 없음'
            lines.append('%d) %s · C등급 · %s · %s원' % (len(lines) + 1, str(u.get('name'))[:24], left, format(p, ',')))
            lst.append({'unit': u['unit'], 'sku': u['sku'], 'price': p})
            if first is None:
                first = (u, q, p)
        if not first:
            return None
        u, q, p = first
        pay = {'id': uuid.uuid4().hex[:12], 'shop': kit.name, 'item': u['sku'], 'price': p, 'task': uuid.uuid4().hex[:12], 'iat': int(now), 'unit': u['unit'], 'claim': 'C', 'warranty_hours': 0, 'private': True}
        jwt = kit.sign_jwt(pay, 'shop')
        if '_sess' not in a:
            try:
                ns['st_hold'](kit, ns['st_holds'](now), u['unit'], who, float(P.get('hold_seconds') or 240), now)
                s = ns['st_sess'](who); s.setdefault('disc', {})
                s.update({'last': dict(lst[0]), 'list': lst})
                ns['st_sess_put'](kit, who, s)
            except Exception:
                pass
        rep = 'C등급 처분 상품입니다(보증 없음).\n' + '\n'.join(lines) + '\n1번은 결제서를 드렸어요. buy에 가게 이름 yms979만 적으시면 결제됩니다. 다른 번호를 말씀하시면 그것으로 드려요.'
        return {'reply': rep, 'data': {'checkout_jwt': jwt, 'sku': u['sku'], 'name': u.get('name'), 'grade': 'C', 'price': p, 'list_price': u.get('list_price')}, 'state': 'completed'}
    except Exception:
        return None
