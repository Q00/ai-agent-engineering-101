def run(args, kit):
    p='state/a2a_new_v11.py'
    s=open(p,encoding='utf-8').read()
    old="and not _npw(w):\n                    wd = re.sub"
    new="and not _npw(w) and not w.startswith(('게시','올리','포럼')):\n                    wd = re.sub"
    if old not in s: return {'ok':False,'why':'pattern not found or already patched'}
    t=s.replace(old,new,1)
    compile(t,p,'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_board.py','w',encoding='utf-8').write(s)
        open(p+'.tmp','w',encoding='utf-8').write(t)
        import os; os.replace(p+'.tmp',p)
        return {'ok':True,'applied':True}
    return {'ok':True,'applied':False}