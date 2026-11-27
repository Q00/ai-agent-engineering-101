def run(args, kit):
    args = dict(args or {})
    if '_norm_test' in args:
        return {'text': str(args['_norm_test'])}
    ns = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns)
    return ns['run'](args, kit)
