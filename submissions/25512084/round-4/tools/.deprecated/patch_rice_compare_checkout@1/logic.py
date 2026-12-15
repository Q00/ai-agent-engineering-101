from pathlib import Path
import os
P=Path('data/merchant_grade_info.py')
A='    if not (explicit_multi or multi_grade or separate):return core.answer(args,kit)\n'
MARK='# RICE_COMPARE_CHECKOUT_V1'
INSERT=r'''    # RICE_COMPARE_CHECKOUT_V1
    if len(text)<=360 and not explicit_multi and (not ids or ids[0][0].lower()=='g08f8a849') and set(g.upper() for g in _GRADE.findall(text))=={'B','C'}:
        if re.search(r'새청무\s*(?:쌀\s*)?5\s*kg\b',text,re.I) and re.search(r'각\s*등급|각각|등급별',text) and re.search(r'재고|수량',text) and re.search(r'기한',text) and re.search(r'결제서[^.!?\n]{0,22}(?:부탁|주세요|발급해)',text):
            if not re.search(r'말고|제외|빼고|아닌|이하|이상|이내|예산|최대|최소|짜리|특가|임박|환불|취소|다른|다만|대신|그리고|함께|두\s*품목|\d\s*개|\d\s*포|구매하겠|구매할게|사겠습니다|살게|결제하겠|결제할게|주문하겠|주문할게|하지\s*마|발급\s*말|발급\s*없이|필요\s*없',text):
                result=_single_sku_count(core,kit,'G08f8a849',['B','C'])
                if result==_WAIT:return dict(_WAIT)
                return {'reply':result['reply']+'\n결제를 원하시면 B 또는 C 중 한 등급을 골라 새청무 5kg 결제서를 요청해 주세요.','state':'input_required'}
'''
Q='안녕하세요. 집에서 먹을 새청무쌀 5kg 찾는데요. 글에 C등급 10,900원, B등급 12,500원이라 하셨지요? 각 등급 남은 기한하고 실제 재고 확인해 주시고, 상품·등급·가격 적힌 결제서도 부탁드릴게요.'
def transform(s):
    if MARK in s:return s
    if s.count(A)!=1:raise ValueError('anchor changed')
    return s.replace(A,INSERT+A,1)
def verify(s):
    d={'__name__':'rice_compare_test'}
    exec(compile(s,str(P),'exec'),d)
    calls=[]
    class Core:
        def answer(self,a,k):return {'reply':'existing path'}
    def fake(c,k,sku,grades):
        calls.append((sku,grades));return {'reply':'B: 현재 재고 / C: 현재 재고. 결제서는 발급하지 않았습니다.','state':'input_required'}
    def ask(t):return d['_dispatch']({'text':t},None,Core())
    d['_single_sku_count']=fake
    r=ask(Q)
    assert r['state']=='input_required' and not r.get('data') and '한 등급을 골라' in r['reply'] and 'B: 현재 재고' in r['reply'],r
    assert calls==[('G08f8a849',['B','C'])],calls
    assert ask('새청무쌀 5kg B등급 결제서 발급해 주세요.')=={'reply':'existing path'}
    for t in (Q+' 예산 12,000원 이하입니다.', Q+' G3c4127d8', Q.replace('새청무쌀','백미'),Q.replace('5kg','2kg'),Q+' 결제서는 발급하지 마세요.',Q+' B등급을 사겠습니다.',Q.replace('재고','가격'),Q.replace('기한','가격'),Q.replace('부탁드릴게요','확인 대상입니다')):ask(t)
    assert len(calls)==1,calls
    d['_single_sku_count']=lambda *a: dict(d['_WAIT'])
    assert ask(Q)==d['_WAIT']
    return 12
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('bad mode')
    src=P.read_text();out=transform(src);checks=verify(out)
    applied=mode=='apply' and not kit.testing and out!=src
    if applied:
        if P.read_text()!=src:raise ValueError('source changed')
        P.with_suffix('.py.rice_compare.bak').write_text(src)
        tmp=P.with_suffix('.py.rice_compare.tmp');tmp.write_text(out);os.replace(tmp,P)
    return {'ok':True,'checks':checks,'changed':out!=src,'applied':applied}