import py_compile, shutil, os
P='state/a2a_new_v11.py'
PROM='''def _prom(ws):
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
        if not hit: return ''
        n = 23
        try:
            r = httpx.get('https://market.ourolabs.ai/api/restock', timeout=1.5).json()
            n = max(0, int((float(r.get('opens_at')) - time.time()) // 60)) + 3
        except Exception: pass
        who = str(globals().get('_WHO') or ''); sku = hit[1].get('sku')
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
        p = '은' if 0xAC00 <= ord(w[-1]) <= 0xD7A3 and (ord(w[-1]) - 0xAC00) % 28 else '는'
        return '죄송해요, %s%s 지금 없어요. 다음 입고(약 %d분 뒤)에 A·B급으로 들여놓을게요. 그때 오시면 먼저 챙겨 드릴게요.' % (w, p, n)
    except Exception:
        return ''

'''
def run(args, kit):
    s = open(P, encoding='utf-8').read()
    if '_prom(' in s: return {'ok': True, 'note': 'already'}
    a1 = "    return '죄송해요, ' + '·'.join(ok[:4]) + _p + ' 지금 저희 가게에 없어요.'"
    a2 = "line = '죄송해요, %s는 지금 저희 가게에 없어요.' % wd"
    a3 = "    who = str(a.get('claimed_from') or '')\n    stale"
    a4 = 'def _flow(a, kit, ns):'
    a5 = '지금 저희 가게에 없어요)\\.)'
    for x in (a1, a2, a3, a4, a5):
        if s.count(x) < 1: return {'ok': False, 'missing': x[:40]}
    s = s.replace(a1, "    return _prom(ok[:4]) or ('죄송해요, ' + '·'.join(ok[:4]) + _p + ' 지금 저희 가게에 없어요.')", 1)
    s = s.replace(a2, "line = _prom([wd]) or ('죄송해요, %s는 지금 저희 가게에 없어요.' % wd)", 1)
    s = s.replace(a3, "    global _WHO\n    _WHO = str(a.get('claimed_from') or '')\n" + a3, 1)
    s = s.replace(a4, PROM + a4, 1)
    s = s.replace(a5, '지금 저희 가게에 없어요|지금 없어요\\. 다음 입고\\(약 \\d+분 뒤\\)에 A·B급으로 들여놓을게요\\. 그때 오시면 먼저 챙겨 드릴게요)\\.)', 1)
    if not args.get('apply') or kit.testing:
        try:
            compile(s, 'x', 'exec'); return {'ok': True, 'compiled': True, 'applied': False}
        except Exception as e: return {'ok': False, 'err': str(e)[:200]}
    tmp = P + '.new'
    open(tmp, 'w', encoding='utf-8').write(s)
    try: py_compile.compile(tmp, doraise=True)
    except Exception as e:
        os.remove(tmp); return {'ok': False, 'err': str(e)[:200]}
    shutil.copy(P, 'state/a2a_new_v11_bak_promise.py')
    os.replace(tmp, P)
    return {'ok': True, 'applied': True}
