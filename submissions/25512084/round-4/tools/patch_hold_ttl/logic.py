import os,re,py_compile,shutil

def _find(path):
    if path:return path
    base=os.path.dirname(os.path.abspath(__file__))
    for root in [os.getcwd(), os.path.dirname(base), os.path.dirname(os.path.dirname(base))]:
        p=os.path.join(root,'data','merchant_core.py')
        if os.path.isfile(p):return p
    return None

def run(args,kit):
    args=args or {}
    ttl=int(args.get('ttl') or 120)
    mode=str(args.get('mode') or 'apply')
    cand=_find(args.get('path'))
    if not cand:return {'ok':False,'error':'merchant_core.py not found'}
    with open(cand,encoding='utf8') as f:src=f.read()
    hits=re.findall(r'HOLD_TTL\s*=\s*(\d+)',src)
    if not hits:return {'ok':False,'error':'HOLD_TTL not found','file':cand}
    old=int(hits[0])
    if old==ttl:return {'ok':True,'applied':False,'already':old,'file':cand}
    new=re.sub(r'HOLD_TTL\s*=\s*\d+', 'HOLD_TTL=%d'%ttl, src, count=1)
    if mode=='dry_run':
        return {'ok':True,'dry_run':True,'old':old,'new':ttl,'changed':True,'file':cand}
    bak=cand+'.bak_ttl'
    shutil.copyfile(cand,bak)
    tmp=cand+'.tmp'
    with open(tmp,'w',encoding='utf8') as f:f.write(new)
    try:
        py_compile.compile(tmp,doraise=True)
    except Exception as e:
        os.remove(tmp)
        return {'ok':False,'compile_error':str(e)[:200],'backup':bak}
    os.replace(tmp,cand)
    return {'ok':True,'applied':True,'old':old,'new':ttl,'backup':bak,'file':cand}
