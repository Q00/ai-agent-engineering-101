import os

def run(args, kit):
    p='data/merchant_core.py'
    with open(p,encoding='utf-8') as f:s=f.read()
    old='(left%%3600)//60'
    if old not in s:return {'ok':True,'changed':False}
    with open(p+'.bak','w',encoding='utf-8') as f:f.write(s)
    new=s.replace(old,'(left%3600)//60')
    try:compile(new,p,'exec')
    except SyntaxError as e:return {'ok':False,'changed':False,'compile_error':str(e)}
    with open(p,'w',encoding='utf-8') as f:f.write(new)
    return {'ok':True,'changed':True}
