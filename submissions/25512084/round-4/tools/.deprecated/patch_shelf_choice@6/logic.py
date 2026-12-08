import os, re, shutil, time

P='data/merchant_switch.py'
 
LQ5_START='    got=None\n    # LQ5'

BLOCK2 = (
"""    # LQ6: \uae30\ud55c \ub118\ub118 \uc694\uccad \u2192 \uac19\uc740 SKU \ub0b4 \uc794\uc5ec\uae30\ud55c \ucd5c\uc7a5 \uc720\ub2db \uc6b0\uc120
"""
"""    _lq6=bool(re.search(r'\ub118\ub118|\ub125\ub125|\ub11b\ub11b|\ub118\uc4f0|\ub35c\\s*\uae34|\uc624\ub798|\uae38\uac8c|\uc5ec\uc720|\uae30\ud55c\uc774?\\s*\uae34',q))
"""
"""    if _lq6:
"""
"""        _s6=sk.group(0).lower() if sk else ''
"""
"""        if not _s6 and got:_s6=str(got[1].get('sku','')).lower()
"""
"""        if not _s6 and mem:_s6=str(mem.get('sku') or '').lower()
"""
"""        _gg6=grade
"""
"""        try:
"""
"""            _pg6=core._pick_grade(q)
"""
"""        except Exception:
"""
"""            _pg6=None
"""
"""        if _pg6 is not None:_gg6=_pg6
"""
"""        elif not gm:_gg6=None
"""
"""        if _s6:
"""
"""            try:
"""
"""                _g6=core.find_unit(inv,cn,_s6,_gg6,now,budget,longest=True)
"""
"""            except Exception:
"""
"""                _g6=None
"""
"""            if _g6:got=_g6
"""
)

ANCHOR='    if not got:\n        brief=core.stock_brief(inv,cn,now)'

def _base():
    d=os.path.dirname(os.path.abspath(__file__))
    for _ in range(7):
        p=os.path.join(d,P)
        if os.path.exists(p): return p
        d=os.path.dirname(d)
    return P

def _strip_lq5(src):
    i=src.find(LQ5_START)
    if i<0: return src, False
    j=src.find('    got=None\n', i+len(LQ5_START))
    if j<0:
        j=i
    else:
        j=j+len('    got=None\n')
    return src[:i]+src[j:], True

def run(args,kit):
    p=args.get('path') or _base()
    if not os.path.exists(p):
        return {'ok':False,'error':'missing','path':p}
    src=open(p,encoding='utf-8',errors='replace').read()
    if args.get('mode')=='selftest':
        rx=re.compile(r'\ub118\ub118|\ub125\ub125|\ub11b\ub11b|\ub118\uc4f0|\ub35c\s*\uae34|\uc624\ub798|\uae38\uac8c|\uc5ec\uc720|\uae30\ud55c\uc774?\s*\uae34')
        toks=['\uae30\ud55c\uc774 \ub354 \ub118\ub118\ud55c \uc7ac\uace0 \uc788\ub098\uc694','\ub2e8\uc21c \uad6c\ub9e4 \ubb38\uc758','\ub354 \uc624\ub798 \uac00\ub294 \uac83']
        return {'ok':True,'mode':'selftest','hits':[t for t in toks if rx.search(t)],'anchor':ANCHOR in src}
    src2,removed=_strip_lq5(src)
    if 'LQ6' in src2:
        return {'ok':True,'applied':0,'removed_v5':removed,'note':'already'}
    if ANCHOR not in src2:
        return {'ok':False,'error':'anchor missing','removed_v5':removed}
    out=src2.replace(ANCHOR, BLOCK2+ANCHOR, 1)
    try:
        compile(out,p,'exec')
    except SyntaxError as e:
        return {'ok':False,'error':'compile','detail':str(e),'removed_v5':removed}
    if args.get('mode')=='dry_run':
        return {'ok':True,'applied':0,'dry_run':True,'removed_v5':removed}
    bak=p+'.bak_lq6_%d'%int(time.time())
    shutil.copyfile(p,bak)
    with open(p,'w',encoding='utf-8') as f:
        f.write(out)
    try:
        compile(open(p,encoding='utf-8').read(),p,'exec')
        err=None
    except SyntaxError as e:
        err=str(e)
    return {'ok':err is None,'applied':1,'removed_v5':removed,'backup':bak,'compile_error':err}
