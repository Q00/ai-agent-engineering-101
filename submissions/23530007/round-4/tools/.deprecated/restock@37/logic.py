def run(args, kit):
    src = open('state/restock_v35.py', encoding='utf-8').read()
    ns = {'__name__': 'rw'}
    exec(src, ns)
    return ns['run'](args, kit)
