def run(args, kit):
    ns = {}
    try:
        exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns)
        return ns['run'](args, kit)
    except Exception:
        return {'reply': '죄송합니다, 잠시 확인이 늦었습니다. 찾으시는 물건을 한 번 더 말씀해 주세요.', 'state': 'input_required'}
