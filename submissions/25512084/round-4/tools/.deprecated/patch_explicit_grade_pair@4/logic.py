import os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
B=P.with_name('merchant_grade_info.before_pair_v3.py')
T=P.with_name('merchant_grade_info.pair_v3.tmp')
EDITS=[('정보만 확인할게요|구매하지 않고 가격과','정보만 확인할게요|구매하지 않고 결제서도 발급하지 마세요|구매하지 않고 가격과'),('결제서는 아직 필요 없어요[.!?。]?','(?:결제서는 아직 필요 없어요|결제서는 발급하지 마세요)[.!?。]?')]
def patch(s):
    if 'EXPLICIT_GRADE_PAIR_V2' not in s: raise ValueError('required baseline missing')
    for old,new in EDITS:
        if new in s: continue
        if s.count(old)!=1: raise ValueError('anchor mismatch')
        s=s.replace(old,new,1)
    return s
def verify(s):
    n={'__file__':str(P)};exec(compile(s,str(P),'exec'),n)
    calls=[]
    def info(c,k,label,g=None):
        calls.append((label,g));return '계란 | SKU Gab7c8b3d | 등급 '+str(g)
    n['_info']=info;n['_count_snapshot']=lambda k:({'1':('gab7c8b3d','B',None),'2':('gab7c8b3d','C',None)},0)
    for q in ('정보 조회만 합니다. 구매하지 않고 결제서도 발급하지 마세요. 한계란 유정란 20구 B등급과 C등급 각각 재고 수량, 가격과 소비기한을 알려주세요.','한계란 난각번호 1번 유정란 20구, B등급과 C등급 각각 재고 수량과 가격, 소비기한을 알려주세요. 결제서는 아직 필요 없어요.','한계란 유정란 20구 B등급과 C등급 각각 가격 알려주세요. 결제서는 발급하지 마세요.'):
        calls.clear();r=n['_dispatch']({'text':q},None,None)
        expected=2 if '재고 수량' in q else 0
        assert [g for _,g in calls]==['B','C'] and r['reply'].count('유효 재고 1개')==expected and not r.get('data'),(calls,r)
    for q in ('B등급과 C등급 각각 가격 확인하고 사겠습니다','B등급과 B등급 각각 가격','B등급과 C등급 각각 5000크레딧 이하 가격'):
        calls.clear();assert n['_dispatch']({'text':'한계란 유정란 20구 '+q},None,None)==n['_ASK'] and not calls

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('unknown mode')
    s=P.read_text();out=patch(s);verify(out)
    if mode=='apply' and s!=out:
        if B.exists() and B.read_text()!=s:raise ValueError('backup conflict')
        if not B.exists():B.write_text(s)
        T.write_text(out);os.replace(T,P)
    return {'ok':True,'changed':out!=s,'applied':mode=='apply' and s!=out}
