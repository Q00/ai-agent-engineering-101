import os, re, ast
from pathlib import Path
P=Path('data/merchant_switch.py')
MARK='# SINGLE_STOCK_COUNT_V1'
ANCHOR='    if _pending_short and not refuse:\n'
ADD=r'''    # SINGLE_STOCK_COUNT_V1
    if (refuse or not _explicit_buy(q)) and not _pending_short and not changed:
        det += _single_stock_count(q, inv, cn, s, ug, now, budget, core)
'''
HELP=r'''

def _single_stock_count(q, inv, cn, sku, grade, now, budget, core):
    if not re.search(r'재고\s*(?:수량|개수|몇)|몇\s*(?:개|팩|봉|병|롤)\s*(?:있|남)|(?:남은|보유)\s*수량',q):return ''
    if re.search(r'임박|특가|이상|이내|이하|최소|같은\s*조건|[0-9,]+\s*(?:원|크레딧)|[0-9]+\s*(?:시간|일)',q):return ''
    try:
        seen=set()
        for z in inv:
            if not isinstance(z,dict) or not isinstance(z.get('unit'),str) or not z['unit']:continue
            if z.get('expires_at') is not None:float(z['expires_at'])
            choice=core.find_unit([z],cn,sku,grade,now,budget)
            if choice and choice[3]==grade:seen.add(z['unit'])
        return (' | 동일 등급 유효 재고 %d개(보류분 포함 가능, 안내 가격·기한은 위 유닛 기준)' % len(seen)) if seen else ''
    except Exception:
        return ''
'''
def transform(s):
    if MARK in s:return s
    if s.count(ANCHOR)!=1 or 'BUYER_FEE_QUOTE_V1' not in s:raise ValueError('unrecognized baseline')
    return s.replace(ANCHOR,ADD+ANCHOR,1)+HELP

def verify(s):
    tree=ast.parse(s);compile(tree,str(P),'exec'); n=[x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='_single_stock_count'];assert len(n)==1
    ns={'re':re};exec(compile(ast.Module(body=n,type_ignores=[]),str(P),'exec'),ns)
    class C:
        def find_unit(self,inv,cn,sku,g,now,budget):
            z=inv[0]
            if z['sku']==sku and z['grade']==g and float(z.get('expires_at',200))>now and (budget is None or z['price']<=budget):return (20,z,z['price'],g)
    base={'unit':'1','sku':'s','grade':'C','price':4000}; inv=[base,base,dict(base,unit='2'),dict(base,unit='3',grade='B'),dict(base,unit='4',expires_at=90),dict(base,unit='5',sku='other'),dict(base,unit='6',price=5000)]
    f=lambda q,b=4500:ns['_single_stock_count'](q,inv,{},'s','C',100,b,C())
    assert '2개' in f('재고 수량 알려주세요. 결제서는 발급하지 마세요.')
    assert '3개' in f('재고 수량 알려주세요.',None)
    assert f('가격만 알려주세요.')=='' and f('임박 특가 재고 몇 개 있나요?')=='' and f('4,000크레딧 재고 수량')==''
    assert not f('재고 수량',1000)
    guard=[x for x in ast.walk(tree) if isinstance(x,ast.If) and any(isinstance(y,ast.Call) and isinstance(y.func,ast.Name) and y.func.id=='_single_stock_count' for y in ast.walk(x.test) + [] )] if False else None

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('invalid mode')
    before=P.read_text();after=transform(before);verify(after)
    apply=mode=='apply' and not kit.testing and before!=after
    if apply:
        if P.read_text()!=before:raise ValueError('changed concurrently')
        P.with_suffix('.py.single_count.bak').write_text(before)
        tmp=P.with_suffix('.py.single_count.tmp');tmp.write_text(after);os.replace(tmp,P)
    return {'ok':True,'applied':apply,'changed':before!=after,'isolated_checks':6}
