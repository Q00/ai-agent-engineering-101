import os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
OLD=r'결제서는 아직 필요 없어요|결제서는 발급하지 마세요'
NEW=OLD+r'|정보만 확인합니다|정보 조회만 합니다'
MARK='# EXPLICIT_GRADE_PAIR_V5'

def transform(s):
    if s.count(MARK)!=1: raise ValueError('baseline not verified')
    lines=s.splitlines(keepends=True)
    ix=[i for i,line in enumerate(lines) if 'tail=re.sub(' in line and OLD in line]
    if len(ix)!=1: raise ValueError('ambiguous patch location')
    i=ix[0]
    if NEW not in lines[i]: lines[i]=lines[i].replace(OLD,NEW,1)
    return ''.join(lines)

def verify(src):
    ns={};exec(compile(src,str(P),'exec'),ns)
    ns['_count_snapshot']=lambda k:({'b':('gab7c8b3d','B',200),'c':('gab7c8b3d','C',200),'c2':('gab7c8b3d','C',220),'expired':('gab7c8b3d','C',90)},100)
    class Core:
        def answer(self,args,kit):
            q=args['text']
            if q=='한계란 20구 B등급 결제서 발급해 주세요.': return {'data':{'mock':1}}
            assert q.startswith('한계란 난각번호 1번 계란 20구 '),q
            try: kit.sign_jwt
            except RuntimeError: pass
            else: raise AssertionError('signing available')
            g='B' if 'B등급' in q else 'C'
            return {'reply':f'한계란 | SKU Gab7c8b3d | 가격 4200크레딧 | 등급 {g} | 소비기한 예시','state':'input_required'}
    head='한계란 난각번호 1번 계란 20구의 B등급과 C등급 각각 가격, 재고 수량, 가장 이른 소비기한을 알려주세요.'
    for prefix,suffix in [('', ' 결제서는 발급하지 마세요.'),('', ' 정보만 확인합니다. 결제서는 발급하지 마세요.'),('[자가진단: 정보 조회 전용, 구매 의사 없음] ', ' 정보 조회만 합니다. 결제서는 발급하지 마세요. 결제서는 발급하지 마세요.')]:
        a=ns['_dispatch']({'text':prefix+head+suffix},object(),Core());r=a['reply']
        assert a['state']=='input_required' and not a.get('data') and all(v in r for v in ['등급 B','등급 C','재고 1개','재고 2개']), a
    a=ns['_dispatch']({'text':head+' 정보만 확인합니다. 결제서도 발급해 주세요.'},object(),Core())
    assert a==ns['_ASK'],a
    assert ns['_dispatch']({'text':'한계란 20구 B등급 결제서 발급해 주세요.'},object(),Core()).get('data')=={'mock':1}

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('invalid mode')
    old=P.read_text();new=transform(old);verify(new);changed=old!=new
    apply=changed and mode=='apply' and not kit.testing
    if apply:
        if P.read_text()!=old:raise RuntimeError('source changed')
        P.with_suffix('.py.pair_v6.bak').write_text(old)
        tmp=P.with_suffix('.py.pair_v6.tmp');tmp.write_text(new);os.replace(tmp,P)
    return {'ok':True,'changed':changed,'applied':apply,'isolated_checks':5}
