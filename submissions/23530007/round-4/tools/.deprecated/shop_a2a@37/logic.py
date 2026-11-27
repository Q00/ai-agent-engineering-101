import re, time, json, os

FRESH = re.compile(r'(신선한|싱싱한|신선하게|싱싱하게|기한\s*넉넉한|유통기한\s*넉넉한|제일\s*신선한|가장\s*신선한)\s*(걸로요?|것으로|거로요?|것|걸|거)?')
CODE = re.compile(r'\(?\s*(?:SKU\s*)?(?<![0-9A-Za-z])(G[0-9a-f]{8})(?![0-9A-Za-z])\s*\)?')
NOC = re.compile(r'(?<![A-Za-z])[Cc]\s*(등급)?\s*(은|는|만)?\s*(좀\s*)?(빼|제외|말고|싫|안\s*(돼|되|사))')

def no_c(t):
    return bool(NOC.search(str(t or '')))

def fresh_strip(t):
    s = FRESH.sub(' ', str(t or ''))
    s = re.sub(r'\s+', ' ', s).strip()
    return s if len(s) >= 2 else str(t or '')

def san(text, disp=None):
    try:
        if disp is None:
            disp = json.load(open('state/aliases.json', encoding='utf-8')).get('display', {})
        def f(m):
            n = disp.get(m.group(1))
            return n if n else '그 상품'
        return CODE.sub(f, str(text))
    except Exception:
        return text

def san_r(r):
    try:
        if isinstance(r, dict) and r.get('reply'):
            r = dict(r, reply=san(r['reply']))
    except Exception:
        pass
    return r

def dict_front(t):
    try:
        d = {}
        exec(open('tools/a2a_dict/logic.py', encoding='utf-8').read(), d)
        return d['dc_front'](t)
    except Exception:
        return t, None

def rp_row(args, r, ms):
    a = args if isinstance(args, dict) else {}
    r = r if isinstance(r, dict) else {}
    skus = []
    d = r.get('data')
    if isinstance(d, dict):
        cs = d.get('checkouts')
        if isinstance(cs, list):
            for c in cs:
                if isinstance(c, dict) and c.get('sku'):
                    skus.append(c['sku'])
        if not skus and d.get('sku'):
            skus.append(d['sku'])
    ans = '(defer)' if r.get('defer') else str(r.get('reply') or '')
    return {'t': time.time(), 'who': str(a.get('claimed_from') or ''), 'q': str(a.get('text') or '')[:120], 'a': ans[:200], 'skus': skus, 'ms': int(ms)}

def rp_log(args, r, ms, kit):
    try:
        if getattr(kit, 'testing', False):
            return
        with open('state/replies.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(rp_row(args, r, ms), ensure_ascii=False) + '\n')
    except Exception:
        pass

def _inner(args, kit):
    try:
        ni = {}
        exec(open('tools/a2a_info/logic.py', encoding='utf-8').read(), ni)
        r = ni['in_handle'](args, kit)
        if r is not None:
            return r
    except Exception:
        pass
    nd = None
    try:
        nd = {}
        exec(open('tools/a2a_dum/logic.py', encoding='utf-8').read(), nd)
        t = nd['du_take'](args, kit)
        if t is not None:
            return t
    except Exception:
        nd = None
    ns = {'__name__': 'shop_a2a_v30'}
    exec(open('state/shop_a2a_v30.py', encoding='utf-8').read(), ns)
    r = ns['run'](args, kit)
    if nd:
        try:
            r2 = nd['du_after'](args, kit, r)
            if isinstance(r2, dict) and (r2.get('reply') or r2.get('defer')):
                return r2
        except Exception:
            pass
    return r

def run(args, kit):
    if isinstance(args, dict) and '_fs' in args:
        return {'text': fresh_strip(args['_fs'])}
    if isinstance(args, dict) and '_nc' in args:
        return {'nc': no_c(args['_nc'])}
    if isinstance(args, dict) and '_san' in args:
        return {'text': san(args['_san'], args.get('_disp'))}
    if isinstance(args, dict) and '_rp' in args:
        return rp_row({'claimed_from': 'x', 'text': 'q' * 300}, args['_rp'], 12)
    if isinstance(args, dict) and '_dc' in args:
        c, r = dict_front(args['_dc'])
        return {'clean': fresh_strip(c), 'reply': r}
    t0 = time.time()
    nc = False
    try:
        if isinstance(args, dict) and args.get('text'):
            nc = no_c(args['text'])
            args = dict(args, text=fresh_strip(args['text']))
            c, rep = dict_front(args['text'])
            if rep:
                r = san_r({'reply': rep, 'state': 'completed'})
                rp_log(args, r, (time.time() - t0) * 1000, kit)
                return r
            args = dict(args, text=c)
    except Exception:
        pass
    if nc:
        os.environ['A2A_NO_C'] = '1'
    try:
        r = san_r(_inner(args, kit))
    finally:
        os.environ.pop('A2A_NO_C', None)
    rp_log(args, r, (time.time() - t0) * 1000, kit)
    return r