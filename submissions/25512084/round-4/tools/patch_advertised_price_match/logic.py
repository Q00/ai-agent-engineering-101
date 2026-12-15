from pathlib import Path
from types import SimpleNamespace
import os,time
P=Path('data/merchant_switch.py')
MARK='# ADVERTISED_INFO_PRICE_V2'
A='    # QUOTE_PIN_V1\n'
B="    det+=_buyer_fee_quote_v1(q,p)  # BUYER_FEE_QUOTE_V1\n"
NEW=r'''    # ADVERTISED_INFO_PRICE_V2
    info_prices=[] if _explicit_buy(q) else re.findall(r'(?<![\d,.-])([0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*(?:크레딧|원)\s*짜리',q)
    if info_prices:
        choices=[]
        if len(info_prices)==1:
            amount=int(info_prices[0].replace(',',''))
            short=bool(re.search(r'공지|게시글|올리신|특가',q) and re.search(r'임박|짧',q))
            for candidate in inv:
                if str(candidate.get('sku','')).lower()!=s:continue
                choice=core.find_unit([candidate],cn,s,grade,now,budget)
                if choice and choice[2]==amount and (not short or 0<choice[0]<=24*3600):choices.append(choice)
        if not choices:
            return {'reply':'문의하신 상품에서 지정 가격과 조건에 일치하는 재고는 확인되지 않습니다. 결제서는 발급하지 않았습니다.','state':'input_required'}
        left,u,p,ug=(max if _lq7 else min)(choices,key=lambda x:x[0])
'''
AFTER="    if info_prices:\n        return {'reply':det+' 결제서는 발급하지 않았습니다.','state':'input_required'}\n"
def transform(s):
    if MARK in s:return s
    if 'ADVERTISED_PRICE_MATCH_V1' not in s or s.count(A)!=1 or s.count(B)!=1:raise ValueError('unexpected baseline')
    return s.replace(A,NEW+A,1).replace(B,B+AFTER,1)
def verify(s):
    d={'__name__':'advertised_info_test'};exec(compile(s,str(P),'exec'),d)
    sku='G02595b69';name='Fresh 한끼해줘 1+등급란 40구 특란';now=time.time()
    rows=[dict(sku=sku,unit=u,name=name,grade=g,price=p,expires_at=now+t) for u,g,p,t in [('b','B',10490,180000),('c','C',990,3500),('cc','C',4990,100000)]]
    def find(seq,cn,k,g,t,b,longest=False):
        cand=[(u['expires_at']-t,u,u['price'],u['grade']) for u in seq if k==u['sku'].lower() and (not g or g==u['grade']) and (b is None or u['price']<=b)]
        return (max if longest else min)(cand,key=lambda r:r[0]) if cand else None
    c=SimpleNamespace(_m=lambda:SimpleNamespace(),normalize=lambda a:a,fetch_inv=lambda k:rows,catalog_map=lambda k:{sku.lower():{'name':name}},load_mem=lambda a:(None,None),find_unit=find,price_offer=lambda u,p,q,short:p,save_mem=lambda *a,**kw:None,_kst=lambda e:'KST')
    calls=[]
    def sign(k,u,p,t,n,c,recovery=False):
        calls.append(u['unit']);return 'fake-'+u['unit'],u['grade']
    d['_signed_switch']=sign
    def send(t):return d['answer']({'text':name+' '+t,'task_id':'test'},None,c)
    for t,p in [('10,490원짜리의 실제 등급과 소비기한만 알려주세요. 결제서는 발급하지 마세요.',10490),('4,990크레딧짜리 등급 알려주세요.',4990),('공지 임박 990원짜리 소비기한 문의입니다.',990)]:
        r=send(t);assert not r.get('data') and f'{p:,}크레딧' in r['reply'],r
    for t in ('11,000원짜리 재고 있나요?','10,490원짜리 C등급 기한 알려주세요.','10,490원짜리 또는 990원짜리 기한 알려주세요.'):
        r=send(t);assert not r.get('data') and '확인되지 않습니다' in r['reply'],r
    assert not calls
    assert send('10,490원짜리 구매하겠습니다. 결제서 부탁합니다.')['data']['checkout_jwt']=='fake-b'
    assert not send('11,000원짜리 구매하겠습니다. 결제서 부탁합니다.').get('data')
    return 8
def run(args,kit):
    m=args.get('mode','dry_run')
    if m not in ('dry_run','apply'):raise ValueError('invalid mode')
    base=P.read_text();out=transform(base);n=verify(out);apply=base!=out and m=='apply' and not kit.testing
    if apply:
        if P.read_text()!=base:raise ValueError('concurrent update')
        Path(str(P)+'.price_v2.bak').write_text(base)
        t=Path(str(P)+'.price_v2.tmp');t.write_text(out);os.replace(t,P)
    return {'ok':True,'checks':n,'changed':base!=out,'applied':apply}