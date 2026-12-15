import json, re, time, hashlib, base64, datetime
PE_F = 'state/personas.json'
PE_LOG = 'state/persona_log.jsonl'
PE_NO = '죄송합니다, 찾으시는 물건은 지금 없습니다'
PE_VAGUE = ('뭐 있', '뭐있', '뭐가 있', '추천', '아무거나', '장 보러', '장보러', '골라 주', '괜찮은 거', '뭘 사')
PE_MUL = {'kg': 1000, 'l': 1000}
PE_LAST = {}

def pe_get(who, a=None):
    if a and '_pe' in a:
        return a['_pe'] or {}
    try:
        c = json.load(open(PE_F, encoding='utf-8')).get('customers') or {}
        p = c.get(str(who or ''))
        return p if isinstance(p, dict) else {}
    except Exception:
        return {}

def pe_arm(name, P=None):
    try:
        ab = (P or {}).get('persona_ab')
        if isinstance(ab, dict) and ab.get('on') is False:
            return 'on'
    except Exception:
        pass
    return 'on' if int(hashlib.md5(str(name).encode('utf-8')).hexdigest(), 16) % 2 == 0 else 'off'

def pe_log(kit, row):
    PE_LAST.clear()
    PE_LAST.update(row)
    try:
        if getattr(kit, 'testing', False):
            return
        with open(PE_LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    except Exception:
        pass

def _ts(x):
    try:
        if isinstance(x, (int, float)):
            return float(x)
        return datetime.datetime.fromisoformat(str(x).replace('Z', '+00:00')).timestamp()
    except Exception:
        return None

def pe_life(u, now):
    e, s = _ts(u.get('expires_at')), _ts(u.get('supplied_at'))
    if not e or not s or e <= s:
        return None
    return max(0.0, (e - now) / (e - s))

def pe_fresh(ops, fresh, fmin, now):
    if fresh not in ('picky', 'loose', 'any') or len(ops) < 2:
        return ops
    try:
        f = float(fmin) if fmin is not None else 0.37
    except Exception:
        f = 0.37
    out, pos = list(ops), {}
    for i, o in enumerate(ops):
        pos.setdefault(o['u'].get('sku'), []).append(i)
    for sku, idx in pos.items():
        if len(idx) < 2:
            continue
        lst = [ops[i] for i in idx]
        L = lambda o: pe_life(o['u'], now)
        if fresh == 'picky':
            new = sorted(lst, key=lambda o: -(L(o) if L(o) is not None else -1))
        else:
            ok = sorted([o for o in lst if L(o) is not None and L(o) >= f], key=L)
            new = ok + [o for o in lst if not any(o is k for k in ok)]
        for i, o in zip(idx, new):
            out[i] = o
    return out

def _gunit(r):
    d = (r or {}).get('data') or {}
    if d.get('unit'):
        return d['unit']
    j = d.get('checkout_jwt') or (d.get('checkouts') or [None])[0]
    if isinstance(j, dict):
        j = j.get('checkout_jwt') or j.get('jwt')
    try:
        p = str(j).split('.')[1]
        return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4))).get('unit')
    except Exception:
        return None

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

def pe_head(p, rep=''):
    h = ''
    un = [n for n in (_nm(x) for x in (p.get('unmet_now_in_stock') or [])[:2]) if n]
    if un:
        h += '찾으시던 %s 들어왔어요. ' % '·'.join(un)
    lb = p.get('last_buy_from_us')
    try:
        ours = int(p.get('ours') or 0)
    except Exception:
        ours = 0
    if '없어요' in str(rep) or (isinstance(lb, dict) and lb.get('grade') == 'C'):
        return h
    if ours >= 2 and isinstance(lb, dict) and _nm(lb):
        g = (' %s등급' % lb['grade']) if lb.get('grade') in ('A', 'B', 'C') else ''
        h += '지난번 %s%s 잘 드셨어요? ' % (_nm(lb), g)
    return h

def pe_vague(text):
    return any(w in str(text or '') for w in PE_VAGUE)

def _sug(p, avail, Q):
    ls, seen = [], []
    for s in (p.get('suggest') or []):
        if s in seen or len(ls) >= 2:
            continue
        u = next((x for x in avail if x.get('sku') == s and str(x.get('grade')) in ('A', 'B')), None)
        if u:
            seen.append(s)
            ls.append('%s(%s) %s등급 %s원' % (_nm(u), s, u.get('grade'), format(int(Q(u)['price']), ',')))
    return (('많이 찾으시는 것: ' + ', '.join(ls) + '\n') if ls else ''), seen

def pe_sug(p, avail, Q):
    return _sug(p, avail, Q)[0]

def _logl(a, kit, ns, r, row, now):
    try:
        un = _gunit(r)
        if un:
            us = a['_units'] if '_units' in a else ns['st_inventory'](kit).get('units', [])
            u = next((x for x in us if x.get('unit') == un), None)
            lf = pe_life(u, now) if u else None
            row['life'] = round(lf, 2) if lf is not None else None
    except Exception:
        pass
    pe_log(kit, row)

def pe_apply(a, kit, ns, bflow):
    name, now = a.get('claimed_from'), time.time()
    try:
        P = ns['st_params']()
    except Exception:
        P = {}
    arm = pe_arm(name, P)
    p0 = pe_get(name, a)
    p = p0 if arm == 'on' else {}
    row = {'t': now, 'who': name, 'arm': arm, 'head': False, 'sug': [], 'pack': (p or {}).get('pack'), 'fresh': (p0 or {}).get('fresh'), 'life': None}
    r = None
    if arm == 'off' or not p:
        try:
            r = bflow(a, kit, ns)
            return r
        finally:
            _logl(a, kit, ns, r, row, now)
    orig, pack, fr = ns.get('m_rank'), p.get('pack'), p.get('fresh')
    if orig and (pack in ('small', 'large') or fr in ('picky', 'loose', 'any')):
        def wr(ops, *x, **k):
            o = orig(ops, *x, **k)
            try:
                return pe_fresh(pe_rank(o, pack), fr, p.get('fresh_min'), now)
            except Exception:
                return o
        ns['m_rank'] = wr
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
            who = str(name or '')
            units = a['_units'] if '_units' in a else ns['st_inventory'](kit).get('units', [])
            shelf = a['_shelf'] if '_shelf' in a else ns['st_shelf'](kit)
            am, holds = ns['st_arm'](who), ns['st_holds'](now)
            avail = [u for u in units if not ns['st_held_by_other'](holds, u.get('unit'), who)]
            sug, row['sug'] = _sug(p, avail, lambda u: ns['pr_quote'](u, shelf, am, P, now))
        head = '' if a.get('history') else pe_head(p, rep)
        row['head'] = bool(head)
        r['reply'] = head + sug + rep
    except Exception:
        pass
    finally:
        _logl(a, kit, ns, r, row, now)
    return r

def run(args, kit):
    return {'ok': True, 'small': pe_size('계란 20구'), 'large': pe_size('계란 40구'), 'arm_x': pe_arm('x')}
