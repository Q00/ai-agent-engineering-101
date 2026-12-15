import os,ast

def run(args,kit):
    p='data/merchant_core.py'
    with open(p,encoding='utf-8') as f:s=f.read()
    old="if is_tofu and not any(x in q for x in ('말고','제외','아닌','빼고')):"
    if old not in s:return {'ok':False,'reason':'pattern_not_found'}
    ast.parse(s)
    s=s.replace(old,'if is_tofu:',1)
    ast.parse(s)
    t=p+'.tmp'
    with open(t,'w',encoding='utf-8') as f:f.write(s)
    os.replace(t,p)
    return {'ok':True,'applied':1}
