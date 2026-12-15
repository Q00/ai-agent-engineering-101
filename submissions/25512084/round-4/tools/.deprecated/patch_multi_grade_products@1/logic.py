from pathlib import Path
import os
ANCHOR='    if explicit_multi:\n'
MARK='# MULTI_GRADE_PRODUCTS_V1'
BRANCH='''    # MULTI_GRADE_PRODUCTS_V1
    if separate and multi_grade:
        text=_clean(text)
        head,tail=text.split('각각',1)
        if not _MULTI.search(tail) or _GRADE.search(head) or _MULTI.search(head):return dict(_ASK)
        parts=re.split(r'\\s*(?:,|·)\\s*|\\s+(?:그리고|및)\\s+|(?:와|과)\\s+',head.strip(' ,·'))
        if not 2<=len(parts)<=3 or any(not p or len(p)>95 or not _ALLOWED.fullmatch(p) for p in parts):return dict(_ASK)
        labels=[_label(p) for p in parts]
        if any(not p for p in labels) or len(set(labels))!=len(labels):return dict(_ASK)
        lines=[];seen=set()
        for p in labels:
            group=[r for g in ('A','B','C') if (r:=_info(core,kit,p,g))]
            if not group:
                lines.append(p+': 판매 조건을 확인하지 못했습니다.');continue
            keys={_sku(r) for r in group}
            if len(keys)!=1 or seen.intersection(keys):return dict(_ASK)
            seen.update(keys);lines.extend(group)
    elif explicit_multi:
'''
def patch(s):
    if MARK in s:return s
    if s.count(ANCHOR)!=1:raise ValueError('unexpected branch')
    return s.replace(ANCHOR,BRANCH,1)
def verify(s):
    ns={'__file__':'isolated.py'};exec(compile(s,'isolated.py','exec'),ns)
    class Core:
        def answer(self,args,kit):
            assert '결제서는 필요 없습니다' in args['text']
            for name in ('sign','sign_jwt','pay'):
                try:getattr(kit,name)
                except RuntimeError:pass
                else:raise AssertionError(name)
            if '둥굴레차' in args['text'] and 'C등급' in args['text']:
                return {'reply':'동서 둥굴레차 | SKU G0746760c | 가격 2,090크레딧 | 등급 C | 소비기한 테스트','state':'input_required'}
            return {'reply':'확인되지 않음','state':'input_required'}
    ns['_count_snapshot']=lambda kit:({'x':('g0746760c','C',100)},1)
    result=ns['_dispatch']({'text':'정보 조회만 합니다. 동서 둥굴레차 50T와 맥심 모카골드 커피믹스 180T 각각 현재 등급별 수량, 가격, 소비기한을 비교해 주세요.'},object(),Core())
    assert '2,090크레딧' in result['reply'] and '맥심 모카골드 커피믹스 180T: 판매 조건을 확인하지 못했습니다.' in result['reply'] and not result.get('data')
    result=ns['_dispatch']({'text':'동서 둥굴레차 50T 및 커피믹스 각각 등급별 재고 수량을 알려 주세요.'},object(),Core())
    assert '유효 재고 1개' in result['reply']
    result=ns['_dispatch']({'text':'둥굴레차와 커피믹스 각각 등급별 1000크레딧 이하만'},object(),Core())
    assert result==ns['_ASK']
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('bad mode')
    p=Path('data/merchant_grade_info.py');s=p.read_text(encoding='utf8');t=patch(s);verify(t)
    applied=mode=='apply' and t!=s and not kit.testing
    if applied:
        b=p.with_name('merchant_grade_info.before_multi_products.py');b.write_text(s,encoding='utf8')
        q=p.with_name('merchant_grade_info.multi.tmp');q.write_text(t,encoding='utf8');os.replace(q,p)
    return {'ok':True,'applied':applied,'changed':s!=t,'checks':['partial_offer','count_verified','constraints_preserved','no_signing']}
