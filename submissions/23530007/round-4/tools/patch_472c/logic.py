import os
def run(args, kit):
    p='state/a2a_new_v11.py'
    o=open(p,encoding='utf-8').read()
    a="오시면 3% 더 깎아 드릴게요.' % (w, p, n)"
    if a not in o: return {'ok':False,'missing':True}
    s=o.replace(a,"오시면 3%% 더 깎아 드릴게요.' % (w, p, n)",1)
    compile(s,p,'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_472c.py','w',encoding='utf-8').write(o)
        open(p+'.tmp','w',encoding='utf-8').write(s); os.replace(p+'.tmp',p)
        return {'ok':True,'applied':True}
    return {'ok':True,'applied':False}