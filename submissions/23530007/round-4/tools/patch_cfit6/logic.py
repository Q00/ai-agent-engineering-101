import os
def run(args, kit):
    p='state/a2a_new_v11.py'
    s=open(p,encoding='utf-8').read()
    old='e - now > 3 * 3600'
    n=s.count(old)
    if n==0:
        return {'changed':0,'note':'pattern not found'}
    t=s.replace(old,'e - now > 6 * 3600')
    compile(t,p,'exec')
    if not args.get('apply') or kit.testing:
        return {'would_change':n}
    open('state/a2a_new_v11_bak_cfit6.py','w',encoding='utf-8').write(s)
    tmp=p+'.tmp'
    open(tmp,'w',encoding='utf-8').write(t)
    os.replace(tmp,p)
    return {'changed':n}
