import os
def run(args, kit):
    src='state/a2a_new_v11_bak_514.py'; dst='state/a2a_new_v11.py'
    t=open(src,encoding='utf-8').read()
    compile(t,src,'exec')
    if not args.get('apply') or kit.testing:
        return {'ok':True,'len':len(t),'applied':False}
    tmp=dst+'.tmp'
    open(tmp,'w',encoding='utf-8').write(t)
    os.replace(tmp,dst)
    return {'ok':True,'len':len(t),'applied':True}
