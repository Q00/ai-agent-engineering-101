import os, re, shutil, time

P='data/merchant_switch.py'
MARK='# LQ5'
BLOCK = '''    got=None
    # LQ5: longq(기한 넉넉/더 긴/오래/여유) 요청 → 같은 SKU 내 잔여기한 최장 유닛 우선 선택
    _lq=bool(re.search(r'\ub123\ub123|\ub125\ub125|\ub11b\ub11b|\ub118\uc4f0|\ub35c\\s*\uae34|\uc624\ub798|\uae38\uac8c|\uc5ec\uc720|\uae30\ud55c\uc774?\\s*\uae34',q))
    if _lq:
        _tsk=sk.group(0).lower() if sk else str((mem or {}).get('sku') or '')
        if not _tsk:
            try:
                _r,_w=core.pick6(q,inv,cn,now,grade,budget)
                if _r:_tsk=str(_r[1].get('sku','')).lower()
            except Exception:
                _tsk=''
        if _tsk:
            try:
                got=core.find_unit(inv,cn,_tsk,grade,now,budget,longest=True)
            except Exception:
                got=None
'''
OLD='    got=None\n'

def _base():
    d=os.path.dirname(os.path.abspath(__file__))
    for _ in range(7):
        p=os.path.join(d,P)
        if os.path.exists(p): return p
        d=os.path.dirname(d)
    return P

def _compile_ok(p):
    try:
        src=open(p,encoding='utf-8',errors='replace').read()
        compile(src,p,'exec')
        return True,None
    except SyntaxError as e:
        return False,str(e)

def run(args,kit):
    p=args.get('path') or _base()
    if not os.path.exists(p):
        return {'ok':False,'error':'missing','path':p}
    src=open(p,encoding='utf-8',errors='replace').read()
    if args.get('mode')=='selftest':
        toks=['\ub354 \ub11b\ub11b\ud55c \uac83 \uc788\ub098\uc694','\uae30\ud55c\uc774 \ub354 \uae38\uc5c8\uc73c\uba74','\uae30\ud55c\uc774 \ub0b4\uc77c \uc0c8\ubc85\uae4c\uc9c0\uba74 \ubd80\ub2f4, \ub354 \ub123\ub123\ud55c \uc7ac\uace0 \uc788\ub098?','\ub2e8\uc21c \uad6c\ub9e4 \ubb38\uc758']
        rx=re.compile(r'\ub123\ub123|\ub125\ub125|\ub11b\ub11b|\ub118\uc4f0|\ub35c\s*\uae34|\uc624\ub798|\uae38\uac8c|\uc5ec\uc720|\uae30\ud55c\uc774?\s*\uae34')
        return {'ok':True,'mode':'selftest','hits':[t for t in toks if rx.search(t)]}
    if MARK in src:
        return {'ok':True,'applied':0,'marker':True,'note':'already'}
    idx=src.find('def answer(args,kit,core):')
    if idx<0:
        idx=src.find('def answer(')
    if idx<0:
        return {'ok':False,'error':'no answer'}
    head=src[:idx]; tail=src[idx:]
    pos=tail.find(OLD)
    if pos<0:
        return {'ok':False,'error':'anchor not found'}
    new_tail=tail[:pos]+BLOCK+tail[pos+len(OLD):]
    out=head+new_tail
    try:
        compile(out,p,'exec')
    except SyntaxError as e:
        return {'ok':False,'error':'compile','detail':str(e)}
    if args.get('mode')=='dry_run':
        return {'ok':True,'applied':0,'dry_run':True,'marker':True,'added_lines':BLOCK.count(chr(10))}
    bak=p+'.bak_lq5_%d'%int(time.time())
    shutil.copyfile(p,bak)
    with open(p,'w',encoding='utf-8') as f:
        f.write(out)
    ok,err=_compile_ok(p)
    return {'ok':ok,'applied':1,'marker':True,'backup':bak,'compile_error':err}
