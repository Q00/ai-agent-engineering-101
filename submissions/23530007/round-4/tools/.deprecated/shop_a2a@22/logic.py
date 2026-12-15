GREET = '안녕하세요, yms979 동네 식품가게입니다. 찾으시는 물건(예: 쌀 5kg, 계란, 김치, 두부)을 말씀해 주시면 등급·남은 기한·가격과 주문서를 바로 드립니다.'
BUSY = '죄송합니다, 잠시 확인이 늦었습니다. 찾으시는 물건을 한 번 더 말씀해 주세요.'

def _norm(args):
    if not isinstance(args, dict):
        args = {'text': '' if args is None else str(args)}
    a = dict(args)
    t = a.get('text')
    a['text'] = t if isinstance(t, str) else ('' if t is None else str(t))
    if not isinstance(a.get('data'), dict):
        a['data'] = {}
    h = a.get('history')
    a['history'] = [x for x in h if isinstance(x, dict)] if isinstance(h, list) else []
    c = a.get('claimed_from')
    a['claimed_from'] = c if isinstance(c, str) else ('' if c is None else str(c))
    return a

def run(args, kit):
    try:
        a = _norm(args)
    except Exception:
        return {'reply': GREET, 'state': 'input_required'}
    if not a['text'].strip() and not a['data']:
        return {'reply': GREET, 'state': 'input_required'}
    for n in ('a2a_all', 'a2a_new'):
        ns = {}
        try:
            exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
            r = ns['run'](a, kit)
            if isinstance(r, dict) and r.get('defer') is True:
                return {'defer': True}
            if isinstance(r, dict) and isinstance(r.get('reply'), str) and r.get('reply'):
                if 'data' in r and not isinstance(r.get('data'), dict):
                    r.pop('data', None)
                if r.get('state') not in ('input_required', 'completed', 'rejected'):
                    r['state'] = 'input_required'
                return r
        except Exception:
            continue
    return {'reply': BUSY, 'state': 'input_required'}
