import os
from pathlib import Path
P=Path('data/merchant_grade_info.py')
MARK='# SINGLE_SKU_COUNT_V2'
A='    explicit_multi=len(ids)>1\n'
B="    if re.search(r'재고\\s*수량',text):\n"
HELP=r'''
# SINGLE_SKU_COUNT_V2
_COUNT_WORDS=r'(?:수량|몇\s*(?:포|개|팩|봉|병|롤)|개수)'
_COUNT_NO_BUY=r'(?:구매|결제서\s*(?:발급|요청)?)[^.!?\n]{0,35}(?:아닙니다|않습니다|하지\s*마세요|필요\s*없습니다)'
def _sku_count_request(text,ids):
    if len(ids)!=1 or len(text)>460 or not re.search(_COUNT_WORDS,text) or not re.search(_COUNT_NO_BUY,text):return None
    if _BAD.search(text) or re.search(r'특가|임박|환불|반품|그리고|및\s*다른|다른\s*상품|함께|두\s*품목',text):return None
    gs=list(dict.fromkeys(g.upper() for g in _GRADE.findall(text))) or ['A','B','C']
    return _canon_sku(ids[0][0]),gs

def _single_sku_count(core,kit,sku,grades):
    lines=[r for g in grades if (r:=_info(core,kit,sku,g))]
    try:
        snapshot,now=_count_snapshot(kit)
        if not lines:
            if any(s==sku.lower() and g in grades and (e is None or e>now) for s,g,e in snapshot.values()):return dict(_WAIT)
            return {'reply':sku+' 요청 등급의 유효 재고는 0개입니다. 결제서는 발급하지 않았습니다.','state':'input_required'}
        lines=_annotate_counts(lines,snapshot,now)
    except Exception:
        if not lines:return dict(_WAIT)
        lines.append('유효 재고 수량은 확인되지 않았습니다.')
    return {'reply':'현재 확인한 판매 조건입니다. 결제서는 발급하지 않았습니다.\n'+'\n'.join(lines),'state':'input_required'}
'''
def transform(s):
    if MARK in s:return s
    if s.count(A)!=1 or s.count(B)!=1:raise ValueError('baseline changed')
    return s.replace(A,A+'    req=_sku_count_request(text,ids)\n    if req:return _single_sku_count(core,kit,*req)\n',1).replace(B,"    if re.search(_COUNT_WORDS,text):\n",1)+HELP

def verify(s):
    n={};exec(compile(s,str(P),'exec'),n)
    sku='G3c4127d8'; calls=[]
    class C:
        def answer(self,args,kit):
            q=args['text'];calls.append(q)
            for g,p in [('B',4490),('C',3600)]:
                if g+'등급' in q:return {'reply':f'쌀 | SKU {sku} | 가격 {p:,}크레딧 | 등급 {g} | 소비기한 확인','state':'input_required'}
            return {'reply':'확인되지 않습니다.','state':'input_required'}
    n['_count_snapshot']=lambda k:({'1':(sku.lower(),'B',200),'2':(sku.lower(),'C',200),'3':(sku.lower(),'C',90)},100)
    f=lambda q:n['_dispatch']({'text':q},object(),C())
    q='안녕하세요. 2026년 햅쌀 (SKU '+sku+')의 현재 판매 가능한 등급, 가격, 수량, 남은 소비기한을 각각 알려주시겠어요? 결제서 발급이나 구매 요청은 아닙니다.'
    r=f(q);assert r['reply'].count('유효 재고 1개')==2 and not r.get('data')
    r=f(sku+' C등급의 판매 가능 수량은 몇 포인가요? 구매 요청은 아닙니다.');assert '등급 C' in r['reply'] and '등급 B' not in r['reply']
    for q in (sku+' 3,600크레딧짜리 수량 몇 포인가요? 구매 요청은 아닙니다.',sku+' 수량 1포 서명 결제서 주세요.',sku+' G08f8a849 수량? 구매 요청은 아닙니다.',sku+' 임박 수량? 구매 요청은 아닙니다.'):
        assert n['_sku_count_request'](q,list(n['_SKU'].finditer(q))) is None
    assert all('결제서는 필요 없습니다' in q for q in calls)
    return 7

def run(args,kit):
    m=args.get('mode','dry_run')
    if m not in ('dry_run','apply'):raise ValueError('invalid mode')
    before=P.read_text();after=transform(before);checks=verify(after);changed=before!=after
    if changed and m=='apply' and not kit.testing:
        if P.read_text()!=before:raise ValueError('concurrent update')
        Path(str(P)+'.count_v2.bak').write_text(before)
        t=Path(str(P)+'.count_v2.tmp');t.write_text(after);os.replace(t,P)
    return {'ok':True,'checks':checks,'changed':changed,'applied':changed and m=='apply' and not kit.testing}