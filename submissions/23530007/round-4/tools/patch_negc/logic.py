import re
def run(args, kit):
    p='state/shop_a2a_v9.py'
    s=open(p,encoding='utf-8').read()
    old="    neg = [p for p in parts if NEG.search(p)]"
    new="    neg = [p for p in parts if NEG.search(p) and not re.search(r'[ABCabc]\\s*(등급)?\\s*(라|이라|는|은|도|라서)?\\s*(안|못)\\s*(사|살)', p)]"
    if old not in s:
        return {'ok':False,'why':'pattern missing'}
    t=s.replace(old,new,1)
    compile(t,p,'exec')
    if args.get('apply') and not kit.testing:
        open('state/shop_a2a_v9_bak_negc.py','w',encoding='utf-8').write(s)
        open(p+'.tmp','w',encoding='utf-8').write(t)
        import os
        os.replace(p+'.tmp',p)
        return {'ok':True,'applied':True}
    return {'ok':True,'applied':False}
