import os
def run(args, kit):
    p='state/restock_base.py'
    s=open(p,encoding='utf-8').read()
    a="        if 0 <= d <= 65:\n"
    b="        if d > 10: return {'open': False, 'opens_at': w.get('opens_at'), 'fixed': fixed}\n        if 0 <= d <= 10:\n"
    c="    stop = min((w.get('closes_at') or time.time() + 170) - 15, dl - 20)\n"
    d2="    dl = t0 + 192\n"+c
    if a not in s or c not in s:
        return {'error':'anchor missing','done':'dl = t0 + 192' in s}
    n=s.replace(a,b,1).replace(c,d2,1)
    compile(n,'x','exec')
    if kit.testing or not args.get('apply'): return {'ok':True,'len':len(n)}
    open('state/restock_base_bak459.py','w',encoding='utf-8').write(s)
    open(p+'.tmp','w',encoding='utf-8').write(n); os.replace(p+'.tmp',p)
    return {'applied':True}
