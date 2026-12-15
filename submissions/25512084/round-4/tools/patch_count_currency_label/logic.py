import ast,os,re
from pathlib import Path
P=Path('data/merchant_grade_info.py')
B=Path('data/merchant_grade_info_currency.bak')
T=Path('data/merchant_grade_info_currency.tmp')
OLD="    if _BAD.search(text) or re.search(r'특가|임박|환불|반품|그리고|및\\s*다른|다른\\s*상품|함께|두\\s*품목',text):return None"
NEW=r'''    # COUNT_CURRENCY_LABEL_V1
    checked=re.sub(r'(가격|단가)\s*\(\s*크레딧\s*\)',r'\1',text)
    if checked!=text and re.search(r'구매하겠|구매할게|구매할래|구매합니다|사겠습니다|살게|살래|결제하겠|결제할게|결제할래|주문하겠|주문할게|주문할래|(?:구매|주문)\s*(?:부탁|해\s*주세요)|결제서[^.!?\n]{0,15}(?:부탁|주세요)',checked):return None
    if _BAD.search(checked) or re.search(r'특가|임박|환불|반품|그리고|및\s*다른|다른\s*상품|함께|두\s*품목',text):return None'''
TAG='# COUNT_CURRENCY_LABEL_V1'
def candidate(src):
    if TAG in src:
        if src.count(NEW)!=1:raise ValueError('unexpected prior patch')
        return src
    if src.count(OLD)!=1:raise ValueError('unexpected production route')
    return src.replace(OLD,NEW,1)
def verify(src):
    tree=ast.parse(src); names={'_sku_count_request','_canon_sku','_SKU','_GRADE','_BAD','_COUNT_WORDS','_COUNT_NO_BUY'}
    nodes=[n for n in tree.body if (isinstance(n,ast.FunctionDef) and n.name in names) or (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets))]
    env={'re':re};exec(compile(ast.Module(body=nodes,type_ignores=[]),'routing-test','exec'),env)
    def f(t):return env['_sku_count_request'](t,list(env['_SKU'].finditer(t)))
    base='독도사랑 새청무 쌀 5kg, SKU G08f8a849 한 품목. 가능한 등급별로 가격(크레딧), 판매 가능한 수량, 소비기한을 알려주세요. 구매나 결제서 발급 요청은 아닙니다.'
    assert f(base)==('G08f8a849',['A','B','C'])
    assert f(base.replace('가능한 등급별로','C등급'))==('G08f8a849',['C'])
    assert f(base.replace('가격(크레딧)','가격'))==('G08f8a849',['A','B','C'])
    for prefix in ('12,490크레딧 예산. ','3,100원짜리 특가. ','G3c4127d8 함께. ','결제서 발급 부탁드립니다. ','이 조건이면 살게요. ','주문할래요. ','C등급 말고. '):assert f(prefix+base) is None,prefix
    return 10
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('invalid mode')
    src=P.read_text(); out=candidate(src); compile(out,str(P),'exec'); checks=verify(out)
    changed=out!=src
    if changed and mode=='apply':
        if kit.testing:raise ValueError('no writes in tests')
        if P.read_text()!=src:raise ValueError('source changed')
        B.write_text(src);T.write_text(out);os.replace(T,P)
    return {'ok':True,'changed':changed,'applied':changed and mode=='apply','checks':checks}