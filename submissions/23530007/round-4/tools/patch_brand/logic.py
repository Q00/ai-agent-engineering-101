import os
def run(args, kit):
    p='state/a2a_new_v11.py'
    s=open(p,encoding='utf-8').read()
    old="    text = str(a.get('text') or ''); now = time.time(); mins = 20\n"
    if old not in s: return {'ok':False,'why':'line not found or already patched'}
    new="    a = dict(a); a['text'] = str(a.get('text') or '').replace('모던하우스', '').replace('모던 하우스', '')\n"+old
    t=s.replace(old,new,1)
    compile(t,p,'exec')
    if not args.get('apply') or kit.testing: return {'ok':True,'dry':True}
    open('state/a2a_new_v11_bak_brand.py','w',encoding='utf-8').write(s)
    open(p+'.tmp','w',encoding='utf-8').write(t); os.replace(p+'.tmp',p)
    return {'ok':True,'applied':True}
