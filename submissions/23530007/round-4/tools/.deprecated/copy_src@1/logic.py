import os
def run(args, kit):
    for p in ['tools/shop_a2a/logic.py','shop_a2a/logic.py','../tools/shop_a2a/logic.py']:
        if os.path.exists(p):
            s=open(p,encoding='utf-8').read()
            if not kit.testing:
                os.makedirs('state',exist_ok=True)
                open('state/shop_a2a_v9.py','w',encoding='utf-8').write(s)
            return {'path':p,'len':len(s),'break_idx':s.find('BREAK = re.compile')}
    return {'err':'notfound','cwd':os.getcwd(),'ls':os.listdir('.')}
