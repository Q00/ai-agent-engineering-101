def run(args, kit):
    for n in ('a2a_all', 'a2a_new'):
        ns = {}
        try:
            exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
            r = ns['run'](args, kit)
            if isinstance(r, dict) and (r.get('reply') or r.get('defer')):
                return r
        except Exception:
            continue
    return {'reply': '죄송합니다, 잠시 확인이 늦었습니다. 찾으시는 물건을 한 번 더 말씀해 주세요.', 'state': 'input_required'}
