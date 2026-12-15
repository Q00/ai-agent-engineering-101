import os,shutil,py_compile
OLD="' 서명 결제서를 함께 드립니다. 그대로 결제하시면 됩니다.'"
NEW=("' 서명 결제서를 함께 드립니다. 구매자 주문을 먼저 이 SKU·가격으로 열고(/api/orders), "
     "결제서 문구는 옮겨 적지 마시고 이 주문에 그대로 결제하시면 정산됩니다.'")
def _base():
    here=os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        d=os.path.join(here,'data')
        if os.path.isdir(d):
            return d
        here=os.path.dirname(here)
    return None
def run(args,kit):
    rel=args.get('path') or 'merchant_core.py'
    if '..' in rel or not rel.endswith('.py'):
        return {'ok':False,'error':'bad path'}
    base=_base()
    if not base:
        return {'ok':False,'error':'data dir not found'}
    full=os.path.join(base,rel)
    if not os.path.isfile(full):
        return {'ok':True,'occurrences':0,'note':'absent in sandbox'}
    src=open(full,encoding='utf-8').read()
    n=src.count(OLD)
    if args.get('mode')!='apply':
        return {'ok':True,'occurrences':n,'mode':'dry_run'}
    if n==0:
        return {'ok':True,'applied':0,'note':'already patched'}
    bak=full+'.bak_orderhint'
    shutil.copy2(full,bak)
    open(full,'w',encoding='utf-8').write(src.replace(OLD,NEW))
    err=None
    try:
        py_compile.compile(full,doraise=True)
    except Exception as e:
        shutil.copy2(bak,full)
        err=str(e)
    return {'ok':err is None,'applied':n,'compile_error':err,'backup':bak}
