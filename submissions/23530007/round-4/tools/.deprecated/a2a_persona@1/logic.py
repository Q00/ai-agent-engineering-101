import json, re, time
PE_F = 'state/personas.json'
PE_NO = '죄송합니다, 찾으시는 물건은 지금 없습니다'
PE_VAGUE = ('뭐 있', '뭐있', '뭐가 있', '추천', '아무거나', '장 보러', '장보러', '골라 주', '괜찮은 거', '뭘 사')
PE_MUL = {'kg': 1000, 'l': 1000}

def pe_get(who, a=None):
    if a and '_pe' in a:
        return a['_pe'] or {}
    try:
        c = json.load(open(PE_F, encoding='utf-8')).get('customers') or {}
        p = c.get(str(who or ''))
        return p if isinstance(p, dict) else {}
    except Exception:
        return {}

def pe_size(name):
    m = re.findall(r'(\d+(?:\.\d+)?)\s*(kg|ml|g|l|구|개입|입|병|개|팩|봉)', str(name or ''), re.I)
    if not m:
        return None
    t = 1.0
    for n, u in m:
        t *= float(n) * PE_MUL.get(u.lower(), 1)
    return t or None

def pe_rank(ops, pack):
    if pack not in ('small', 'large') or len(ops) < 2:
        return ops
    cat = ops[0]['u'].get('category')
    grp = [o for o in ops if o['u'].get('category') == cat and pe_size(o['u'].get('name'))]
    if len({pe_size(o['u'].get('name')) for o in grp}) < 2:
        return ops
    sg = 1 if pack == 'small' else -1
    grp.sort(key=lambda o: (str((o.get('q') or {}).get('grade') or o['u'].get('grade')) == 'C', sg * pe_size(o['u'].get('name'))))
    ids = {id(o) for o in grp}
    return grp + [o for o in ops if id(o) not in ids]

def _nm(x):
    if isinstance(x, dict):
        x = x.get('name') or x.get('item') or x.get('sku') or ''
    return re.sub(r'\[[^\]]*\]\s*', '', str(x))[:30].strip()

def pe_head(p):
    h = ''
    un = [n for n in (_nm(x) for x in (p.get('unmet_now_in_stock') or [])[:2]) if n]
    if un:
        h += '찾으시던 %s 들어왔어요. ' % '·'.join(un)
    lb = p.get('last_buy_from_us')
    try:
        ours = int(p.get('ours') or 0)
    except Exception:
        ours = 0
    if ours >= 2 and isinstance(lb, dict) and _nm(lb):
        g = (' %s등급' % lb['grade']) if lb.get('grade') in ('A', 'B', 'C') else ''
        h += '지난번 %s%s 잘 드셨어요? ' % (_nm(lb), g)
    return h

def pe_vague(text):
    return any(w in str(text or '') for w in PE_VAGUE)

def pe_sug(p, avail, Q):
    ls, seen = [], set()
    for s in (p.get('suggest') or []):
        if s in seen or len(ls) >= 2:
            continue
        u = next((x for x in avail if x.get('sku') == s and str(x.get('grade')) in ('A', 'B')), None)
        if u:
            seen.add(s)
            ls.append('%s(%s) %s등급 %s원' % (_nm(u), s, u.get('grade'), format(int(Q(u)['price']), ',')))
    return ('많이 찾으시는 것: ' + ', '.join(ls) + '\n') if ls else ''

def pe_apply(a, kit, ns, bflow):
    p = pe_get(a.get('claimed_from'), a)
    if not p:
        return bflow(a, kit, ns)
    orig, pack = ns.get('m_rank'), p.get('pack')
    if orig and pack in ('small', 'large'):
        ns['m_rank'] = lambda ops, *x, **k: pe_rank(orig(ops, *x, **k), pack)
    try:
        r = bflow(a, kit, ns)
    finally:
        if orig:
            ns['m_rank'] = orig
    try:
        if not isinstance(r, dict) or not r.get('reply'):
            return r
        rep, text = str(r['reply']), str(a.get('text') or '')
        sug = ''
        if rep.startswith(PE_NO) or pe_vague(text):
            now, who = time.time(), str(a.get('claimed_from') or '')
            units = a['_units'] if '_units' in a else ns['st_inventory'](kit).get('units', [])
            P = ns['st_params']()
            shelf = a['_shelf'] if '_shelf' in a else ns['st_shelf'](kit)
            arm, holds = ns['st_arm'](who), ns['st_holds'](now)
            avail = [u for u in units if not ns['st_held_by_other'](holds, u.get('unit'), who)]
            sug = pe_sug(p, avail, lambda u: ns['pr_quote'](u, shelf, arm, P, now))
        head = '' if a.get('history') else pe_head(p)
        r['reply'] = head + sug + rep
    except Exception:
        pass
    return r

def run(args, kit):
    return {'ok': True, 'small': pe_size('계란 20구'), 'large': pe_size('계란 40구')}
