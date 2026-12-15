from pathlib import Path
import os
from types import SimpleNamespace
P=Path('data/merchant_switch.py')
A='    # QUOTE_PIN_V1\n'
B="    hits=list(re.finditer(pattern,q))\n    if len(hits)!=1 or not _explicit_buy(q):return None,conditional_text\n"
NEW=r'''    hits=list(re.finditer(pattern,q))
    if not _explicit_buy(q):return None,conditional_text
    if not hits:
        tagged=list(re.finditer(r'(?<![\d,.-])([0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*(?:크레딧|원)\s*(?:짜리|으로)(?![가-힣])',q))
        if len(tagged)==1:return int(tagged[0][1].replace(',','')),conditional_text
    if len(hits)!=1:return None,conditional_text
'''
SELECT='''    # ADVERTISED_PRICE_MATCH_V1
    if fixed_amount is not None and p != fixed_amount and not echo and not _lq7 and not (re.search(r'공지|게시글|올리신|특가',q) and re.search(r'임박|짧',q)):
        matches=[]
        for candidate in inv:
            if str(candidate.get('sku','')).lower()!=s:continue
            choice=core.find_unit([candidate],cn,s,grade,now,budget)
            if choice and choice[2]==fixed_amount:matches.append(choice)
        if matches:
            left,u,p,ug=min(matches,key=lambda choice:choice[0])
'''
def transform(src):
    if 'ADVERTISED_PRICE_MATCH_V1' in src:return src
    if src.count(A)!=1 or src.count(B)!=1:raise ValueError('unexpected switch source')
    return src.replace(B,NEW).replace(A,SELECT+A)
def check(out):
    d={'__name__':'price_patch_test'};exec(compile(out,str(P),'exec'),d)
    assert d['_fixed_amount_terms']('12,900크레딧으로 결제서 부탁드립니다','q')==(12900,'q')
    assert d['_fixed_amount_terms']('10,490원짜리 가격만 알려주세요','q')==(None,'q')
    assert d['_fixed_amount_terms']('10,490크레딧 이하 결제서 부탁합니다','q')==(None,'q')
    import time
    sku='G02595b69';name='Fresh 한끼해줘 1+등급란 40구 특란'; now=time.time()
    data=[dict(sku=sku,unit='c',name=name,grade='C',expires_at=now+3600,price=990),dict(sku=sku,unit='b',name=name,grade='B',expires_at=now+180000,price=10490)]
    def find(items,cn,s,g,t,b,longest=False):
        return next(((u['expires_at']-t,u,u['price'],u['grade']) for u in items if u['sku'].lower()==s and (not g or u['grade']==g) and (b is None or u['price']<=b)),None)
    core=SimpleNamespace(_m=lambda:SimpleNamespace(),normalize=lambda a:a,fetch_inv=lambda k:data,catalog_map=lambda k:{sku.lower():{'name':name}},load_mem=lambda a:(None,None),find_unit=find,price_offer=lambda u,p,q,short:p,save_mem=lambda *a,**kw:None,_kst=lambda e:'KST')
    d['_signed_switch']=lambda k,u,p,t,n,c,recovery=False:('fake-'+u['unit'],u['grade'])
    def send(q):return d['answer']({'text':q,'task_id':'test'},None,core)
    q='안녕하세요. 공지하신 Fresh 한끼해줘 1+등급란 40구 특란, 10,490원짜리 아직 재고 있나요? 실제 등급과 소비기한 확인해 주시고, 결제서도 부탁합니다.'
    assert send(q)['data']['checkout_jwt']=='fake-b',send(q)
    assert 'data' not in send(q.replace('10,490','11,000'))
    assert 'data' not in send(q.replace('10,490원짜리','10,490원짜리 C등급'))
    assert send(q.replace('10,490','990'))['data']['checkout_jwt']=='fake-c'
    return 7
def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):raise ValueError('bad mode')
    src=P.read_text();out=transform(src);cases=check(out)
    changed=out!=src
    if mode=='apply' and changed:
        P.with_suffix('.price_match.bak').write_text(src)
        t=P.with_suffix('.price_match.tmp');t.write_text(out);os.replace(t,P)
    return {'ok':True,'cases':cases,'changed':changed,'applied':changed and mode=='apply'}