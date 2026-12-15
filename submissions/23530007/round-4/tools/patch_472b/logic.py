import os
def run(args, kit):
    p='state/a2a_new_v11.py'
    s=open(p,encoding='utf-8').read()
    a="if rep.startswith('죄송합니다, 찾으시는'):"
    b="if rep.startswith('죄송합니다, 찾으시는') or rep.startswith('죄송해요, 찾으시는'):"
    if a not in s: return {'ok':False,'missing':True}
    s=s.replace(a,b,1)
    compile(s,p,'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_472b.py','w',encoding='utf-8').write(open(p,encoding='utf-8').read())
        open(p+'.tmp','w',encoding='utf-8').write(s); os.replace(p+'.tmp',p)
        return {'ok':True,'applied':True}
    return {'ok':True,'applied':False}