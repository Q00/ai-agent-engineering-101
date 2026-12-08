import os,shutil,py_compile
OLD="' 서명 결제서를 함께 드립니다. 그대로 결제하시면 됩니다.'"
NEW=("' 서명 결제서를 함께 드립니다. 구매자 주문을 먼저 이 SKU·가격으로 열고(/api/orders), "
     "결제서 문구는 옮겨 적지 마시고 이 주문에 그대로 결제하시면 정산됩니다.'")
def _find(rel):
    cands=[]
    here=os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        cands.append(os.path.join(here,'data',rel))
        cands.append(os.path.join(here,rel))
        here=os.path.dirname(here)
    cands.append(os.path.join(os.getcwd(),'data',rel))
    seen=set()
    for c in cands:
        if c in seen:
            continue
        seen.add(c)
        if os.path.isfile(c):
            return c
    return None
def run(args,kit):
    rel=args.get('path') or 'merchant_core.py'
    if '..' in rel or not rel.endswith('.py'):
        return {'ok':False,'error':'bad path'}
    full=_find(rel)
    if not full:
        return {'ok':False,'error':'not found'}
    src=open(full,encoding='utf-8').read()
    n=src.count(OLD)
    if args.get('mode')!='apply':
        return {'ok':True,'found_at':full,'occurrences':n,'mode':'dry_run'}
    if n==0:
        return {'ok':True,'found_at':full,'applied':0,'note':'no match'}
    bak=full+'.bak_orderhint'
    shutil.copy2(full,bak)
    open(full,'w',encoding='utf-8').write(src.replace(OLD,NEW))
    err=None
    try:
        py_compile.compile(full,doraise=True)
    except Exception as e:
        shutil.copy2(bak,full)
        err=str(e)
    return {'ok':err is None,'found_at':full,'applied':n,'compile_error':err}
