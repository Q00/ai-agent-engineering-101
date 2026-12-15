import ast, os
from pathlib import Path
ANCHOR='    if _pending_short and not refuse:\n'
MARK='# BUYER_FEE_QUOTE_V1'
HELPER='''def _buyer_fee_quote_v1(q,p):
    if not re.search(r'수수료|최종\\s*(?:결제\\s*)?(?:금액|결제액|가격)|총\\s*결제\\s*(?:액|금액)',q):
        return ''
    fee=p//100+210
    return f' | 공식 구매자 점수 기준 비용 {p+fee:,}크레딧 (상품가 {p:,} + 구매자 수수료 {fee:,})'

'''
def build(src):
    if MARK in src:
        return src
    if src.count(ANCHOR)!=1:
        raise ValueError('expected one quote anchor')
    return src.replace(ANCHOR,'    det+=_buyer_fee_quote_v1(q,p)  '+MARK+'\n'+ANCHOR)+ '\n\n'+HELPER

def verify(src):
    compile(src,'merchant_switch.py','exec')
    tree=ast.parse(src)
    helper=[x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='_buyer_fee_quote_v1']
    assert len(helper)==1 and src.count(MARK)==1
    lines=src.splitlines(); n=next(i for i,l in enumerate(lines) if MARK in l)
    assert 'det=' in lines[n-1] and lines[n+1].strip()=='if _pending_short and not refuse:'
    import re
    ns={'re':re}
    exec(compile(ast.Module(body=helper,type_ignores=[]),'fee_helper','exec'),ns)
    f=ns['_buyer_fee_quote_v1']
    assert '3,947' in f('수수료 포함 최종 결제액',3700) and '247' in f('수수료?',3700)
    assert '3,734' in f('총 결제 금액',3490) and '244' in f('최종 금액',3490)
    assert f('동일 조건으로 서명 결제서 발급해 주세요',3700)==''
    return 4

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):
        return {'ok':False,'error':'invalid mode'}
    path=Path('data/merchant_switch.py'); old=path.read_text(); new=build(old); n=verify(new)
    changed=new!=old
    if changed and mode=='apply':
        Path('data/merchant_switch.pre_buyer_fee.py').write_text(old)
        tmp=Path('data/merchant_switch.buyer_fee.tmp'); tmp.write_text(new)
        if path.read_text()!=old:
            raise ValueError('concurrent edit')
        os.replace(tmp,path)
    return {'ok':True,'changed':changed,'applied':changed and mode=='apply','isolated_checks':n}