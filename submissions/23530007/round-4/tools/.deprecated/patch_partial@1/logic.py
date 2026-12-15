def run(args, kit):
    p='state/a2a_new_v11.py'
    s=open(p,encoding='utf-8').read()
    old="if miss and not any(t in x for t in toks for x in rows):"
    new="if miss and not any((t in x) or any(len(w)>=2 and w in t for w in re.findall(r'[가-힣]{2,}', x)) for t in toks for x in rows):"
    if old not in s:
        return {'ok':False,'why':'pattern not found','already':new in s}
    t=s.replace(old,new)
    compile(t,p,'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak398.py','w',encoding='utf-8').write(s)
        open(p+'.tmp','w',encoding='utf-8').write(t)
        import os; os.replace(p+'.tmp',p)
        return {'ok':True,'applied':True}
    return {'ok':True,'applied':False}
