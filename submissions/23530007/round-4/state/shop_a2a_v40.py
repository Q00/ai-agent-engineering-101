import re, time, json, os

FRESH = re.compile(r'(신선한|싱싱한|신선하게|싱싱하게|기한\s*넉넉한|유통기한\s*넉넉한|제일\s*신선한|가장\s*신선한)\s*(걸로요?|것으로|거로요?|것|걸|거)?')
CODE = re.compile(r'\(?\s*(?:SKU\s*)?(?<![0-9A-Za-z])(G[0-9a-f]{8})(?![0-9A-Za-z])\s*\)?')
NOC = re.compile(r'(?<![A-Za-z])[Cc]\s*(등급)?\s*(은|는|만)?\s*(좀\s*)?(빼|제외|말고|싫|안\s*(돼|되|사))')
HASH = re.compile(r'0x[0-9a-fA-F]{64}')
PAYERR = re.compile(r'(이체\s*됐|이체\s*되었|돈이\s*나갔|거절\s*됐는데|거절되었는데|결제는?\s*됐는데|돈만\s*나갔)')
APOL = '불편을 드려 죄송해요. 결제 내역은 사장님 확인 후 처리해 드리겠습니다.'

def pay_err(t):
    t = str(t or '')
    return bool(HASH.search(t) or PAYERR.search(t))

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

def pay_reply(args, kit):
    rep = APOL
    data = None
    try:
        for h in HASH.findall(str(args.get('text') or '')):
            for ln in open('state/refunds.jsonl', encoding='utf-8'):
                try:
                    j = json.loads(ln)
                except Exception:
                    continue
                if str(j.get('ref_tx', '')).lower() == h.lower():
                    return {'reply': '확인해 보니 이 결제는 이미 환불이 나갔습니다: %s 크레딧을 보내 드렸어요. 받으신 내역을 확인해 주세요.' % (int(j['wei']) // 10**15), 'state': 'completed'}
    except Exception:
        pass
    try:
        t = HASH.sub(' ', str(args.get('text') or ''))
        os.environ['A2A_NO_C'] = '1'
        try:
            r = _inner(dict(args, text=t), kit)
        finally:
            os.environ.pop('A2A_NO_C', None)
        d = r.get('data') if isinstance(r, dict) else None
        if isinstance(d, dict) and d.get('checkout_jwt') and not d.get('checkouts') and d.get('grade') in ('A', 'B'):
            rep = APOL + ' 같은 상품 새 주문서를 드려요: ' + str(d.get('name')) + ' ' + str(d.get('grade')) + '등급 ' + str(d.get('price')) + '원, buy에 가게 이름 yms979만 넣으시면 결제됩니다.'
            data = d
    except Exception:
        pass
    out = {'reply': rep, 'state': 'completed'}
    if data:
        out['data'] = data
    return out

def run(args, kit):
    if isinstance(args, dict) and '_pe' in args:
        return {'pe': pay_err(args['_pe'])}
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
    try:
        if isinstance(args, dict) and pay_err(args.get('text')):
            r = pay_reply(args, kit)
            rp_log(args, r, (time.time() - t0) * 1000, kit)
            return r
    except Exception:
        pass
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
