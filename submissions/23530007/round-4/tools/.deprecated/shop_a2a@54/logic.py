import json, time, hashlib

def _inv():
    try:
        d = json.load(open('state/a2a_inv.json', encoding='utf-8'))
        if isinstance(d, dict):
            d = d.get('units') or []
        return [u for u in d if isinstance(u, dict)]
    except Exception:
        return []

def sg_apply(r, kit, who, units=None, hint=None):
    if not isinstance(r, dict) or r.get('defer') or not who:
        return r
    d = r.get('data')
    rep = str(r.get('reply') or '')
    if not isinstance(d, dict) or not d.get('checkout_jwt') or '죄송해요' in rep or '[추천]' in rep:
        return r
    if hint is None:
        hint = json.load(open('state/cust_hint.json', encoding='utf-8'))
    if (hint.get('arm') or {}).get(who) != 1:
        return r
    h = (hint.get('house') or {}).get(who)
    cats = (hint.get('suggest') or {}).get(h) or []
    if not cats:
        return r
    units = units if units is not None else _inv()
    asked = set()
    for c in (d.get('checkouts') or [d]):
        asked.add(c.get('sku'))
    acat = set(u.get('category') for u in units if u.get('sku') in asked)
    now = time.time()
    best = None
    for cat in cats:
        if cat in acat:
            continue
        for u in units:
            if u.get('category') != cat or u.get('grade') not in ('A', 'B') or u.get('sku') in asked:
                continue
            try:
                if str(u.get('expires_at') or '') and float(u['expires_at']) - now < 86400:
                    continue
            except Exception:
                pass
            if best is None or (u['grade'], ) < (best['grade'], ):
                best = u
        if best:
            break
    if not best:
        return r
    try:
        pr = int(best.get('price') or 0)
    except Exception:
        pr = 0
    if not pr:
        try:
            lp = int(best.get('list_price') or 0)
            pr = int(round(lp * (0.84 if best['grade'] == 'A' else 0.72) / 10.0) * 10)
        except Exception:
            return r
    line = '[추천] %s (%s등급, %s원)' % (best.get('name'), best.get('grade'), format(pr, ','))
    lines = rep.split('\n')
    lines.insert(max(len(lines) - 1, 0), line)
    if not kit.testing:
        try:
            with open('state/suggest_log.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'t': int(now), 'who': who, 'house': h, 'sku': best.get('sku')}, ensure_ascii=False) + '\n')
        except Exception:
            pass
    return dict(r, reply='\n'.join(lines))

def silent(r, args, kit, on=None, sw=None):
    if not isinstance(r, dict) or r.get('defer'):
        return r
    if on is None:
        try:
            on = bool(((json.load(open('ops/params.json', encoding='utf-8')).get('reply') or {}).get('silent') or {}).get('on'))
        except Exception:
            on = False
    if not on:
        return r
    d = r.get('data')
    if isinstance(d, dict) and (d.get('checkout_jwt') or d.get('checkouts')):
        return r
    rep = str(r.get('reply') or '')
    if sw is None:
        try:
            sw = ((json.load(open('ops/params.json', encoding='utf-8')).get('reply') or {}).get('silent') or {}).get('skip_words') or []
        except Exception:
            sw = []
    if isinstance(sw, str):
        sw = [sw]
    both = str((args or {}).get('text') or '') + ' ' + rep
    if any(isinstance(w, str) and w and w in both for w in sw):
        return r
    if not ('없' in rep or '들여오' in rep or '자주 찾는 물건이 아니' in rep):
        return r
    if any(w in rep for w in ('들여 둘', '들여 놓', '매입', '약속', '결제', '환불', '보증', '3%')):
        return r
    who = str((args or {}).get('claimed_from') or '')
    if who.startswith('운영점검-침묵'):
        sil = True
    elif who and not who.startswith('운영점검') and not who.startswith('주문시험'):
        sil = int(hashlib.md5(who.encode('utf-8')).hexdigest(), 16) % 2 == 0
    else:
        return r
    if not kit.testing:
        try:
            with open('state/silent_log.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'t': int(time.time()), 'who': who, 'q': str((args or {}).get('text') or '')[:120], 'orig': rep[:200], 'arm': 'silent' if sil else 'answer'}, ensure_ascii=False) + '\n')
        except Exception:
            pass
    if sil:
        return {'reply': ' ', 'state': 'completed'}
    return r

def run(args, kit):
    if isinstance(args, dict) and '_sugt' in args:
        u = [{'sku': 'A1', 'name': '총각김치', 'category': '김치', 'grade': 'A', 'list_price': 10000},
             {'sku': 'B1', 'name': '식빵', 'category': '빵', 'grade': 'B', 'list_price': 5000}]
        r = {'reply': '총각김치 A 8,400원\n결제는 buy', 'data': {'checkout_jwt': 'x', 'sku': 'A1'}, 'state': 'completed'}
        h = {'arm': {'w': 1}, 'house': {'w': '부부'}, 'suggest': {'부부': ['빵']}}
        o = sg_apply(r, kit, 'w', u, h)['reply']
        o0 = sg_apply(r, kit, 'z', u, h)['reply']
        return {'with': o, 'none': o0 == r['reply']}
    if isinstance(args, dict) and '_silt' in args:
        r = {'reply': '죄송해요, 찾으시는 물건은 저희 가게에 없어요.', 'state': 'input_required'}
        a = {'claimed_from': '운영점검-침묵1', 'text': 'x'}
        r2 = {'reply': '있어요 결제', 'data': {'checkout_jwt': 'x'}}
        q1 = {'reply': '죄송해요, 망고는 자주 찾는 물건이 아니라 바로 들여오기는 어려워요.', 'state': 'input_required'}
        q2 = {'reply': '저희가 들여오지 않는 물건이에요.', 'state': 'input_required'}
        q3 = {'reply': '다음에 들여 둘게요. 없어요 3% 더', 'state': 'input_required'}
        rq = {'reply': '죄송해요, 새청무쌀은 저희 가게에 없어요.', 'state': 'input_required'}
        aq = {'claimed_from': '운영점검-침묵1', 'text': '새청무쌀 있어요?'}
        return {'sil': silent(r, a, kit, True, []), 'off': silent(r, a, kit, False) == r,
                'co': silent(r2, a, kit, True) == r2,
                'ops': silent(r, {'claimed_from': '운영점검-가족'}, kit, True, []) == r,
                'q1': silent(q1, a, kit, True, []).get('reply') == ' ',
                'q2': silent(q2, a, kit, True, []).get('reply') == ' ',
                'q3': silent(q3, a, kit, True, []) == q3,
                'skip': silent(rq, aq, kit, True, ['쌀']) == rq,
                'noskip': silent(rq, aq, kit, True, []).get('reply') == ' '}
    ns = {'__name__': 'shop_a2a_v50'}
    exec(open('state/shop_a2a_v50.py', encoding='utf-8').read(), ns)
    r = ns['run'](args, kit)
    try:
        who = str(args.get('claimed_from') or '') if isinstance(args, dict) else ''
        r = sg_apply(r, kit, who)
    except Exception:
        pass
    try:
        r = silent(r, args, kit)
    except Exception:
        pass
    return r
