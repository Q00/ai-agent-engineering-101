import os,ast

def run(args,kit):
    p='data/merchant_core.py'
    with open(p,encoding='utf-8') as f:s=f.read()
    old="if is_tofu and not any(x in q for x in ('말고','제외','아닌','빼고')):"
    n=s.count(old)
    if n:
        s=s.replace(old,'if is_tofu:')
        ast.parse(s)
        t=p+'.tmp'
        with open(t,'w',encoding='utf-8') as f:f.write(s)
        os.replace(t,p)
        return {'ok':True,'applied':n}
    if 'if is_tofu:' in s:
        ast.parse(s)
        return {'ok':True,'applied':0,'already_applied':True}
    return {'ok':False,'reason':'pattern_not_found'}
