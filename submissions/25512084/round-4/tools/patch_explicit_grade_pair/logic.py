import os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
BASE='결제서는 아직 필요 없어요|결제서는 발급하지 마세요|정보만 확인합니다|정보 조회만 합니다'
ADD='정보만 확인하고 결제서는 발급하지 마세요|'+BASE

def transform(s):
    if s.count('# EXPLICIT_GRADE_PAIR_V5')!=1: raise ValueError('baseline not verified')
    ls=s.splitlines(keepends=True)
    ix=[i for i,l in enumerate(ls) if 'tail=re.sub(' in l and BASE in l]
    if len(ix)!=1: raise ValueError('ambiguous target')
    i=ix[0]
    if ADD not in ls[i]: ls[i]=ls[i].replace(BASE,ADD,1)
    return ''.join(ls)

def verify(src):
    ns={};exec(compile(src,str(P),'exec'),ns)
    ns['_count_snapshot']=lambda k:({'b':('g08f8a849','B',200),'c':('g08f8a849','C',210),'c2':('g08f8a849','C',220),'expired':('g08f8a849','C',90)},100)
    single='독도사랑 새청무 쌀 5kg B등급 결제서 발급해 주세요.'
    class Core:
        def answer(self,args,kit):
            q=args['text']
            if q==single:return {'data':{'mock':1}}
            assert q.startswith('독도사랑 새청무 쌀 5kg '),q
            try: kit.sign_jwt
            except RuntimeError: pass
            else: raise AssertionError('signing available')
            g='B' if 'B등급' in q else 'C'
            return {'reply':f'새청무 | SKU G08f8a849 | 가격 9999크레딧 | 등급 {g} | 소비기한 예시','state':'input_required'}
    head='독도사랑 새청무 쌀 5kg B등급과 C등급 각각 재고 수량, 가격, 소비기한을 알려주세요.'
    def call(text):return ns['_dispatch']({'text':text},object(),Core())
    for p,s in [('', ' 결제서는 발급하지 마세요.'),('', ' 정보만 확인합니다. 결제서는 발급하지 마세요.'),('', ' 정보만 확인하고 결제서는 발급하지 마세요.'),('[자가진단: 정보 조회 전용, 구매 의사 없음] ', ' 정보만 확인하고 결제서는 발급하지 마세요. 결제서는 발급하지 마세요.')]:
        a=call(p+head+s);r=a['reply'];assert a['state']=='input_required' and not a.get('data') and all(v in r for v in ['등급 B','등급 C','재고 1개','재고 2개']),a
    for s in [' 정보만 확인하고 결제서도 발급해 주세요.',' 정보만 확인하고 결제서는 발급하지 마세요. 그래도 지금 결제서 주세요.']:
        assert call(head+s)==ns['_ASK']
    assert call(single).get('data')=={'mock':1}

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('invalid mode')
    old=P.read_text();new=transform(old);verify(new);changed=old!=new
    apply=changed and mode=='apply' and not kit.testing
    if apply:
        if P.read_text()!=old:raise RuntimeError('source changed')
        P.with_suffix('.py.pair_v7.bak').write_text(old)
        tmp=P.with_suffix('.py.pair_v7.tmp');tmp.write_text(new);os.replace(tmp,P)
    return {'ok':True,'changed':changed,'applied':apply,'isolated_checks':7}
