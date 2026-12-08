import math
_C={}

def _build():
    with open('data/sq_v6.py',encoding='utf-8') as f:s=f.read()
    changes=[('import httpx,time,json,hashlib,os','import httpx,time,json,hashlib,os,math'),('    for pg in range(MAXP):','    for pg in range(1,MAXP+1):'),("        if new==0:raise Exception('no_progress pg=%d'%pg)",'        if new==0:break'),("    c=u.get('category')\n    return True if c is None else str(c) not in NF","    return u.get('kind') != 'goods' or 'expires_at' not in u"),('    sto=STO*STODAYS*qty\n    gross=sale-sale*FEE//100-NET*qty',"    sto=math.ceil(total*24/100) if u.get('kind')=='goods' else 0\n    gross=sale-math.ceil(sale/100)-max(250,NET*qty)"),('        if left<MIN_H:', '        if not math.isfinite(left) or left<MIN_H:'),('    qty=1;ex=','    if a.get(\'qty\',1)!=1:return {\'ok\':False,\'reason\':\'only_one_unit_supported\'}\n    qty=1;ex=')]
    if 'short_page' in s:raise RuntimeError('stale_short_page')
    for a,b in changes:
        if s.count(a)!=1:raise RuntimeError('unexpected_core_marker: '+a[:40])
        s=s.replace(a,b,1)
    return s

def run(args,kit):
    if 'run' not in _C:
        ns={'__name__':'sq_v9'}
        exec(compile(_build(),'data/sq_v9_built.py','exec'),ns)
        _C['run']=ns['run']
    return _C['run'](args,kit)
