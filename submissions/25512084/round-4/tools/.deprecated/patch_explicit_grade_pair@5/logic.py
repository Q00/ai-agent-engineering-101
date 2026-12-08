import os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
D='    # EXPLICIT_GRADE_PAIR_V2\n'
MARK='    # EXPLICIT_GRADE_PAIR_V5\n'
PREFIX=r'^\s*(?:\[자가진단: 정보 조회 전용, 구매 의사 없음\]\s*){1,2}'
TAIL=r'\s*(?:(?:결제서는 아직 필요 없어요|결제서는 발급하지 마세요)[.!?。]?\s*)+$'

def transform(src):
    if MARK in src:return src
    lines=src.splitlines(keepends=True)
    n=lines.index(D)
    assert 'pair=re.fullmatch' in lines[n-1] and '_clean(text)' in lines[n-1]
    lines[n-1]=lines[n-1].replace('_clean(text)',"_clean(re.sub("+repr(PREFIX)+", '', text, count=1))")
    lines[n]=MARK
    assert 'label=pair[1]' in lines[n+2] and 'tail=re.sub' in lines[n+4]
    lines[n+2]+="        label=re.sub(r'(\\d\\s*(?:구|kg|g|L|팩|병|롤))의$', r'\\1', label, flags=re.I)\n"
    lines[n+4]="        tail=re.sub("+repr(TAIL)+",'',pair[4])\n"
    assert '|소비기한|유통기한' in lines[n+5]
    lines[n+5]=lines[n+5].replace('|소비기한|유통기한',r'|(?:가장\s*(?:이른|가까운)\s*)?소비기한|유통기한')
    return ''.join(lines)

def verify(src):
    s={};exec(compile(src,str(P),'exec'),s)
    class Core:
        def answer(self,args,kit):
            q=args['text']
            if q=='한계란 20구 B등급 결제서 발급해 주세요.':return {'state':'completed','data':{'mock':1}}
            assert q.startswith('한계란 난각번호 1번 계란 20구 ')
            try:kit.sign_jwt
            except RuntimeError:pass
            else:raise AssertionError('signing available')
            g='B' if 'B등급' in q else 'C'
            return {'reply':f'한계란 | SKU Gab7c8b3d | 가격 4200크레딧 | 등급 {g} | 소비기한 예시','state':'input_required'}
    s['_count_snapshot']=lambda k:({'b':('gab7c8b3d','B',200),'c':('gab7c8b3d','C',200),'c2':('gab7c8b3d','C',250),'expired':('gab7c8b3d','C',90)},100)
    head='한계란 난각번호 1번 계란 20구의 B등급과 C등급 각각 '
    for pre in ('','[자가진단: 정보 조회 전용, 구매 의사 없음] '):
        a=s['_dispatch']({'text':pre+head+'가격, 재고 수량, 가장 이른 소비기한을 알려주세요. 결제서는 발급하지 마세요. 결제서는 발급하지 마세요.'},object(),Core())
        assert a['state']=='input_required' and not a.get('data') and '등급 B' in a['reply'] and '등급 C' in a['reply'] and '재고 1개' in a['reply'] and '재고 2개' in a['reply'],a
    a=s['_dispatch']({'text':head+'가격 알려주시고 결제서도 발급해 주세요.'},object(),Core())
    assert a==s['_ASK']
    a=s['_dispatch']({'text':'한계란 20구 B등급 결제서 발급해 주세요.'},object(),Core())
    assert a.get('data')=={'mock':1}

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('bad mode')
    old=P.read_text();new=transform(old);verify(new)
    changed=old!=new;apply=changed and mode=='apply' and not kit.testing
    if apply:
        if P.read_text()!=old:raise RuntimeError('source changed')
        P.with_suffix('.py.pair_v5.bak').write_text(old)
        t=P.with_suffix('.py.pair_v5.tmp');t.write_text(new);os.replace(t,P)
    return {'ok':True,'changed':changed,'applied':apply,'isolated_checks':4}
