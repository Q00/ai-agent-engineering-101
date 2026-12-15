from pathlib import Path
import os
P=Path('data/merchant_grade_info.py')
MARK='    # RICE_COMPARE_CHECKOUT_READ_V2\n'
ANCHOR='    # RICE_COMPARE_CHECKOUT_V1\n'
INSERT=r'''    # RICE_COMPARE_CHECKOUT_READ_V2
    if len(text)<=420 and not explicit_multi and (not ids or ids[0][0].lower()=='g08f8a849') and set(g.upper() for g in _GRADE.findall(text))=={'B','C'}:
        if re.search(r'새청무\s*(?:햅쌀\s*|쌀\s*)?5\s*kg\b',text,re.I) and re.search(r'각\s*등급|각각|등급별',text) and re.search(r'재고|수량',text) and re.search(r'기한',text) and re.search(r'결제서(?:는|도|를)?\s*(?:발급\s*)?(?:하지\s*마세요|말아\s*주세요|필요\s*없습니다)',text):
            if not re.search(r'말고|제외|빼고|아닌|이하|이상|이내|예산|최대|최소|짜리|특가|임박|환불|취소|다른|다만|대신|그리고|함께|두\s*품목|\d\s*개|\d\s*포|구매하겠|구매할게|구매합니다|사겠습니다|살게|결제하겠|결제할게|주문하겠|주문할게|세탁|치킨|커피|보리차|두부|계란|김치|단팥빵|\d+(?<!5)\s*kg\b',text,re.I):
                return _single_sku_count(core,_ReadKit(kit),'G08f8a849',['B','C'])
'''
Q='[자가진단: 정보 조회 전용] 새청무쌀 5kg, C등급 10,900원과 B등급 12,500원 안내를 봤습니다. 각 등급의 남은 소비기한과 실제 재고를 확인해 주세요. 결제서는 발급하지 마세요.'
OLD='새청무쌀 5kg C등급 10,900원과 B등급 12,500원 각 등급 재고와 소비기한을 확인하고 결제서도 부탁드려요.'
def transform(s):
    if MARK in s:
        if s.count(INSERT)!=1:raise ValueError('existing version differs')
        return s
    if s.count(ANCHOR)!=1:raise ValueError('anchor changed')
    return s.replace(ANCHOR,INSERT+ANCHOR,1)
def verify(s):
    d={'__name__':'rice_read_test'};exec(compile(s,str(P),'exec'),d)
    calls=[]
    class Core:
        def answer(self,a,k):return {'reply':'existing path'}
    def fake(c,k,sku,grades):
        if isinstance(k,d['_ReadKit']):
            for name in ('sign','sign_jwt','pay'):
                try:getattr(k,name)
                except RuntimeError:continue
                raise AssertionError(name)
        calls.append((sku,grades,isinstance(k,d['_ReadKit'])))
        return {'reply':'검증된 B/C 재고 및 소비기한. 결제서는 발급하지 않았습니다.','state':'input_required'}
    d['_single_sku_count']=fake
    def ask(t):return d['_dispatch']({'text':t},object(),Core())
    for t in (Q,Q.replace('새청무쌀','새청무 햅쌀'),Q.replace('발급하지 마세요','발급 말아 주세요')):
        r=ask(t);assert '검증된' in r['reply'] and not r.get('data'),r
    assert calls==[('G08f8a849',['B','C'],True)]*3,calls
    for t in (Q+' 예산 12,000원 이하',Q+' G3c4127d8',Q.replace('5kg','2kg'),Q+' B등급을 사겠습니다.',Q.replace('재고','가격'),Q.replace('소비기한','가격'),Q+' 세탁세제도 있나요?', '새청무쌀 5kg B등급 결제서 발급해 주세요.'):
        ask(t)
    assert len(calls)==3,calls
    assert '한 등급을 골라' in ask(OLD)['reply']
    assert calls[-1]==('G08f8a849',['B','C'],False)
    d['_single_sku_count']=lambda *a:dict(d['_WAIT'])
    assert ask(Q)==d['_WAIT']
    return 13
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('bad mode')
    src=P.read_text();out=transform(src);checks=verify(out)
    applied=mode=='apply' and not kit.testing and out!=src
    if applied:
        if P.read_text()!=src:raise ValueError('source changed')
        P.with_suffix('.py.rice_compare_v2.bak').write_text(src)
        tmp=P.with_suffix('.py.rice_compare_v2.tmp');tmp.write_text(out);os.replace(tmp,P)
    return {'ok':True,'checks':checks,'changed':out!=src,'applied':applied}