import os,re,py_compile
BASE=os.path.dirname(os.path.abspath(__file__))
STRONG_LINE="STRONG_BUY=re.compile(r'(살게|살게요|사겠|사겠습니다|구매하겠|구매할게|구매합니다|결제하겠|결제할게|바로\\s*살|주문할게|주문합니다)',re.I)"
OLD="BUY.search(q) and not m.COND.search(q)"
NEW="BUY.search(q) and (not m.COND.search(q) or STRONG_BUY.search(q))"

def _patch(src):
    out=src; added=False
    if 'STRONG_BUY=re.compile' not in out:
        m=re.search(r'^BUY=re\.compile\(.*\)\s*$',out,re.M)
        if not m:return None,'BUY definition not found'
        out=out[:m.end()]+'\n'+STRONG_LINE+out[m.end():]
        added=True
    cnt=out.count(OLD)
    out=out.replace(OLD,NEW)
    return (out,added,cnt),None

def run(args,kit):
    a=args or {}
    mode=a.get('mode') or 'apply'
    src=a.get('source')
    fp=None
    if src is None:
        p=a.get('path') or 'data/merchant_core.py'
        fp=os.path.join(BASE,p)
        src=open(fp,encoding='utf-8').read()
    res,err=_patch(src)
    if err:return {'ok':False,'error':err}
    out,added,cnt=res
    if mode=='dry_run' or a.get('source') is not None:
        return {'ok':True,'dry_run':True,'added_strong':added,'count':cnt,'len_before':len(src),'len_after':len(out)}
    if out==src:return {'ok':True,'applied':False,'count':cnt,'note':'no change'}
    bak=fp+'.bak_buycond'
    open(bak,'w',encoding='utf-8').write(src)
    tmp=fp+'.tmp'
    open(tmp,'w',encoding='utf-8').write(out)
    try:
        py_compile.compile(tmp,cfile=tmp+'.pyc',doraise=True)
    except Exception as e:
        os.remove(tmp)
        return {'ok':False,'compile_error':str(e),'backup':bak}
    os.replace(tmp,fp)
    return {'ok':True,'applied':True,'added_strong':added,'count':cnt,'backup':bak,'compile_error':None}
