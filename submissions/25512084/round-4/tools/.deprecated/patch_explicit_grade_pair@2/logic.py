import os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
B=P.with_name('merchant_grade_info.before_explicit_pair.py')
T=P.with_name('merchant_grade_info.explicit_pair.tmp')
ANCHOR='    if separate and multi_grade:\n'
BLOCK=r'''    pair=re.fullmatch(r'(.{1,95}?)\s*,?\s+([ABC])\s*등급\s*(?:과|와|,|·|/|및)\s*([ABC])\s*등급\s+각각\s+(.*)',_clean(text),re.I|re.S)
    # EXPLICIT_GRADE_PAIR_V2
    if pair and not explicit_multi:
        label=pair[1].strip().removesuffix(',').rstrip()
        grades=[pair[2].upper(),pair[3].upper()]
        tail=re.sub(r'\s*결제서는 아직 필요 없어요[.!?。]?\s*$','',pair[4])
        if not label or not _ALLOWED.fullmatch(label) or _GRADE.search(label) or _MULTI.search(label) or grades[0]==grades[1] or not re.search(r'재고|수량|가격|판매가|기한',tail) or not re.fullmatch(r'(?:재고|수량|가격|판매가|소비기한|유통기한|기한|을|를|과|와|및|알려|주세요|부탁드립니다|[\s,.!?。])+',tail):return dict(_ASK)
        label=_label(label)
        if not label:return dict(_ASK)
        lines=[r for g in grades if (r:=_info(core,kit,label,g))]
        if not lines or len({_sku(r) for r in lines})!=1:return dict(_ASK)
        for g in grades:
            if not any(re.search(r'\|\s*등급\s+'+g+r'\b',line) for line in lines):lines.append(g+'등급: 요청 조건의 재고를 확인하지 못했습니다.')
    el'''
def patch(s):
    if 'EXPLICIT_GRADE_PAIR_V2' in s:
        if BLOCK+ANCHOR.lstrip() not in s:raise ValueError('unexpected existing patch')
        return s
    if s.count(ANCHOR)!=1 or 'EXPLICIT_GRADE_PAIR_V1' in s:raise ValueError('anchor mismatch')
    return s.replace(ANCHOR,BLOCK+ANCHOR.lstrip(),1)
def verify(s):
    n={'__file__':str(P)};exec(compile(s,str(P),'exec'),n)
    calls=[]
    def info(c,k,label,g=None):
        calls.append((label,g));return '계란 | SKU Gab7c8b3d | 등급 '+str(g)
    n['_info']=info;n['_count_snapshot']=lambda k:({'1':('gab7c8b3d','B',None),'2':('gab7c8b3d','C',None)},0)
    label='한계란 난각번호 1번 유정란 20구';text='정보 조회만 합니다. 구매하지 않으며 결제서는 발급하지 말아 주세요. '+label+', B등급과 C등급 각각 재고 수량과 가격, 소비기한을 알려주세요. 결제서는 아직 필요 없어요.'
    r=n['_dispatch']({'text':text},None,None)
    assert calls==[(label,'B'),(label,'C')] and r['reply'].count('유효 재고 1개')==2 and not r.get('data'),(calls,r)
    for q in (label+' B등급과 B등급 각각 가격',label+' B등급과 C등급 각각 가격 확인하고 사겠습니다',label+' B등급과 C등급 각각 5000크레딧 이하 가격'):
        calls.clear();r=n['_dispatch']({'text':q},None,None);assert not calls and r==n['_ASK'],(calls,r)
    calls.clear();r=n['_dispatch']({'text':label+', 등급별 가격과 소비기한'},None,None);assert calls==[(label,g) for g in 'ABC'] and not r.get('data'),(calls,r)
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('unknown mode')
    s=P.read_text();t=patch(s);verify(t)
    if mode=='apply' and t!=s:
        if B.exists() and B.read_text()!=s:raise ValueError('backup conflict')
        if not B.exists():B.write_text(s)
        T.write_text(t);os.replace(T,P)
    return {'ok':True,'changed':s!=t,'applied':mode=='apply' and s!=t}
