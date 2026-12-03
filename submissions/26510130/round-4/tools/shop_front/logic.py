def run(args,kit):
    with open('shop_front_v20_backup.py',encoding='utf-8') as f:
        source=f.read()
    ns={}
    exec(compile(source,'shop_front_v20_backup.py','exec'),ns)
    return ns['run'](args,kit)
