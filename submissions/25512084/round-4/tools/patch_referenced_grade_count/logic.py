from pathlib import Path
import os
P=Path('data/merchant_grade_info.py')
A='    if req:return _single_sku_count(core,kit,*req)\n'
MARK='# REFERENCED_GRADE_COUNT_V1'
NEW=r'''    # REFERENCED_GRADE_COUNT_V1
    if len(ids)==1 and len(text)<=460 and re.search(r'앞서\s*안내하신|방금\s*안내하신',text) and re.search(r'구매나\s*결제서(?:\s*발급)?\s*요청이\s*아닙니다',text) and not re.search(r'구매하겠|구매할게|사겠습니다|살게|결제하겠|결제할게|결제서.{0,12}(?:부탁|주세요)|예산|이하|이상|짜리|특가|임박',text):
        money=r'(?<![\d,.-])(?:[0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*(?:크레딧|원)'
        if re.search(money,text) and _GRADE.search(text):
            cleaned=re.sub(money,' ',text)
            req=_sku_count_request(cleaned,list(_SKU.finditer(cleaned)))
            if req:
                result=_single_sku_count(core,kit,*req)
                if result!=_WAIT:
                    result=dict(result,reply=result['reply']+'\n수량은 인용하신 가격의 보장 수량이 아닌, 현재 확인한 등급별 유효 재고입니다.')
                return result
'''
def transform(s):
    if MARK in s:return s
    if s.count(A)!=1:raise ValueError('dispatch anchor changed')
    return s.replace(A,A+NEW,1)
def verify(s):
    d={'__name__':'refcount_test'};exec(compile(s,str(P),'exec'),d)
    calls=[]
    def count(c,k,sku,gs):
        calls.append((sku,gs));return {'reply':'current','state':'input_required'}
    d['_single_sku_count']=count
    class Core:
        def answer(self,a,k):return {'reply':'core'}
    def send(t):return d['_dispatch']({'text':t},None,Core())
    text='2026년 햅쌀 국산 백미 쌀 2kg (SKU G3c4127d8) 한 품목의 현재 판매 가능 수량을 알고 싶습니다. 앞서 안내하신 B등급 4,490크레딧은 몇 포, C등급 3,600크레딧은 몇 포인지 각각 숫자로 알려주시겠어요? 구매나 결제서 요청이 아닙니다.'
    q='독도사랑 새청무 쌀 5kg (SKU G08f8a849) C등급, 앞서 안내하신 12,900크레딧 상품의 현재 판매 가능 수량은 몇 포인가요? 구매나 결제서 발급 요청이 아닙니다.'
    for t in (text,q):
        r=send(t);assert '보장 수량이 아닌' in r['reply'] and not r.get('data'),r
    assert calls==[('G3c4127d8',['B','C']),('G08f8a849',['C'])],calls
    for t in (text.replace('앞서 안내하신',''),text.replace('구매나 결제서 요청이 아닙니다.',''),text+' G08f8a849',text+' 5,000크레딧 이하',text+' 구매하겠습니다.'):
        send(t)
    assert len(calls)==2,calls
    send('G08f8a849 C등급 수량만 확인합니다. 구매 요청이 아닙니다.')
    assert calls[-1]==('G08f8a849',['C']) and len(calls)==3,calls
    return 8
def run(args,kit):
    m=args.get('mode','dry_run')
    if m not in ('dry_run','apply'):raise ValueError('invalid mode')
    base=P.read_text();out=transform(base);checks=verify(out)
    applied=base!=out and m=='apply' and not kit.testing
    if applied:
        if P.read_text()!=base:raise ValueError('concurrent update')
        Path(str(P)+'.refcount.bak').write_text(base)
        t=Path(str(P)+'.refcount.tmp');t.write_text(out);os.replace(t,P)
    return {'ok':True,'applied':applied,'changed':base!=out,'checks':checks}