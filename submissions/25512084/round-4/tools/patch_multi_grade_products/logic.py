from pathlib import Path
import os
P=Path('data/merchant_grade_info.py')
ANCHOR="    elif separate and not multi_grade:\n        text=_clean(text)\n"
BLOCK=r'''    elif separate and not multi_grade:
        text=_clean(text)
        # EACH_PLAIN_PRODUCTS_V2
        plain=_clean(re.sub(r'^\s*(?:\[자가진단: 정보 조회 전용, 구매 의사 없음\]\s*){1,2}', '', text, count=1))
        ph,_,pt=plain.partition('각각')
        pt=re.sub(r'\s*(?:(?:결제서는 발급하지 마세요|결제서는 발급하지 말아 주세요|정보만 확인합니다)[.!?。]?\s*)+$','',pt)
        if not _GRADE.search(ph) and re.search(r'재고|수량|가격|기한',pt) and re.fullmatch(r'(?:의|현재|재고|수량|등급|가격|판매가|소비기한|유통기한|기한|을|를|과|와|및|알려|주세요|부탁드립니다|[\s,.!?。])+',pt):
            pp=re.split(r'(?:와|과)\s+|\s+(?:및|그리고)\s+|\s*[,·]\s*',ph.strip(' ,·'))
            if 2<=len(pp)<=4 and all(0<len(p)<=95 and _ALLOWED.fullmatch(p) for p in pp) and len(set(pp))==len(pp):
                text=', '.join(pp)+' 각각'+pt
'''
def patch(s):
    if 'EACH_PLAIN_PRODUCTS_V2' in s:return s
    if 'MULTI_GRADE_PRODUCTS_V1' not in s or s.count(ANCHOR)!=1:raise ValueError('unexpected deployed source')
    return s.replace(ANCHOR,BLOCK,1)
def verify(s):
    ns={'__file__':'isolated.py'};exec(compile(s,'isolated.py','exec'),ns)
    ns['_count_snapshot']=lambda k:({'a':('g0746760c','C',200),'b':('g159be1f8','C',150)},100)
    calls=[]
    class Core:
        def answer(self,args,kit):
            for op in ('sign','sign_jwt','pay'):
                try:getattr(kit,op)
                except RuntimeError:pass
                else:raise AssertionError('write capability')
            t=args['text'];calls.append(t)
            assert '결제서는 필요 없습니다' in t
            if 'A등급' in t or 'B등급' in t:return {'reply':'없음'}
            if t.startswith('동서 둥굴레차'):
                return {'reply':'동서 둥굴레차 | SKU G0746760c | 가격 2,090크레딧 | 등급 C | 소비기한 테스트'}
            if t.startswith('반찬천국 취나물'):
                return {'reply':'반찬천국 취나물 | SKU G159be1f8 | 가격 1,850크레딧 | 등급 C | 소비기한 테스트'}
            return {'reply':'없음'}
    def call(t):return ns['_dispatch']({'text':t},object(),Core())
    for t in ('[자가진단: 정보 조회 전용, 구매 의사 없음] 동서 둥굴레차 50T 60g과 반찬천국 취나물 각각의 재고 수량, 등급, 가격, 소비기한을 알려주세요. 결제서는 발급하지 마세요. 결제서는 발급하지 마세요.','동서 둥굴레차 50T와 반찬천국 취나물 각각 재고 수량과 가격을 알려주세요.','동서 둥굴레차 50T 및 반찬천국 취나물 각각 등급별 재고 수량을 알려 주세요.'):
        r=call(t);assert all(x in r['reply'] for x in ('G0746760c','G159be1f8','2,090크레딧','1,850크레딧')) and r['reply'].count('유효 재고 1개')==2 and not r.get('data'),r
    for tail in ('각각 1000크레딧 이하','각각 가격 알려주시고 결제서 주세요'):
        n=len(calls);assert call('동서 둥굴레차와 반찬천국 취나물 '+tail)==ns['_ASK'] and len(calls)==n
    return 5
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('invalid mode')
    src=P.read_text(encoding='utf8');out=patch(src);checks=verify(out);changed=out!=src
    applied=changed and mode=='apply' and not kit.testing
    if applied:
        if P.read_text(encoding='utf8')!=src:raise RuntimeError('source changed; retry')
        P.with_name('merchant_grade_info.before_each_plain.py').write_text(src,encoding='utf8')
        q=P.with_name('merchant_grade_info.each.tmp');q.write_text(out,encoding='utf8');os.replace(q,P)
    return {'ok':True,'changed':changed,'applied':applied,'checks':checks}