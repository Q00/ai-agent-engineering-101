from pathlib import Path
import ast
import re

P=Path('data/merchant_switch.py')
MARK='# SMALL_EGG_PACK_MIXED_V2'
START="    small=bool(re.search(r'(?:더\\s*)?작은\\s*포장|소\\s*포장|적은\\s*수량|작은\\s*팩',q))"
NEW=r'''    # SMALL_EGG_PACK_MIXED_V2
    small=bool(re.search(r'(?:더\s*)?작은\s*포장|소\s*포장|적은\s*수량|작은\s*팩|작은\s*(?:계란|달걀)\s*(?:상품|제품)|(?:10|15|20|30)\s*구',q))
    first,sep,second=q.partition('?')
    stock_question=bool(re.search(r'있나요|있습니까|있어요|남았|남아|재고|확인',first))
    egg40=bool(re.search(r'(?<!\d)40\s*구',first) and re.search(r'계란|달걀|특란|유정란|등급란|g02595b69',first,re.I))
    alt=bool(re.search(r'작은|소\s*포장|적은\s*수량|(?:10|15|20|30)\s*구',second))
    mixed=bool(not exclude and sep and egg40 and stock_question and alt)
    tagged=re.findall(r'(?<![\d,.-])([0-9]{1,3}(?:,[0-9]{3}){1,2}|[0-9]{1,9})\s*(?:크레딧|원)',first) if mixed else []
    amount=int(tagged[0].replace(',','')) if len(tagged)==1 else None
    if mixed and len(tagged)>1:return None
    if not mixed:
        small=bool(re.search(r'(?:더\s*)?작은\s*포장|소\s*포장|적은\s*수량|작은\s*팩',q))
'''
PREFIX=r'''    prefix=''
    if mixed:
        from datetime import datetime,timezone,timedelta
        kst=timezone(timedelta(hours=9))
        today=datetime.fromtimestamp(now,kst).date()
        main_grade=re.search(r'\b([ABC])\s*(?:등급|급)',first,re.I)
        mg=main_grade[1].upper() if main_grade else None
        matched=[]
        for v in inv:
            if str(v.get('sku','')).lower()!='g02595b69':continue
            try:
                exp=float(v['expires_at'])
                day=datetime.fromtimestamp(exp,kst).date()
            except (KeyError,ValueError,TypeError,OverflowError,OSError):continue
            if exp<=now or (re.search(r'오늘(?:\s*까지|\s*만료|\s*소비\s*기한)',first) and day!=today):continue
            if re.search(r'임박',first) and exp-now>86400:continue
            c=core.find_unit([v],cn,'g02595b69',mg,now,budget)
            if c and (amount is None or c[2]==amount):matched.append(c)
        if matched:
            left,v,p,g=min(matched,key=lambda c:c[0])
            name=v.get('name') or cn.get('g02595b69',{}).get('name') or 'Fresh 한끼해줘 40구 특란'
            h,m=divmod(int(left//60),60)
            prefix=f'{name} | SKU G02595b69 | {g}등급 | {p:,}크레딧 | 조건 일치 유효 재고 {len(matched)}개 | 가장 이른 소비기한 {core._kst(v["expires_at"])} (잔여 약 {h}시간 {m}분). 보류 중인 재고가 포함될 수 있습니다.\n'
        else:
            prefix='40구 특란은 문의하신 가격·등급·소비기한에 일치하는 유효 재고를 확인하지 못했습니다.\n'
        alt_grade=re.search(r'\b([ABC])\s*(?:등급|급)',second,re.I)
        grade=alt_grade[1].upper() if alt_grade else None
'''

def patch(s):
    if MARK in s:return s
    anchors=[(START,NEW.rstrip()),('    nums={int(n)',PREFIX+'    nums={int(n)'),("return {'reply':msg+' 결제서는 발급하지 않았습니다.'","return {'reply':prefix+msg+' 결제서는 발급하지 않았습니다.'"),("        _, (left,u,p,g), name=min(choices,key=lambda v:(v[0],-v[1][0],v[1][2]))","        _, (left,u,p,g), name=min(choices,key=lambda v:(v[0],-v[1][0],v[1][2]))\n        count=sum(1 for _,(_,v,vp,vg),_ in choices if (v.get('sku'),vp,vg)==(u.get('sku'),p,g))"),(" (잔여 {int(left//3600)}시간). 구매를 원하시면 이 상품명과 등급을 말씀해 주세요."," (잔여 {int(left//3600)}시간). 동일 상품·등급·가격 유효 재고 {count}개. 구매를 원하시면 이 상품명과 등급을 말씀해 주세요.")]
    for old,new in anchors:
        if s.count(old)!=1:raise ValueError('unexpected source: '+old[:80])
        s=s.replace(old,new,1)
    compile(s,str(P),'exec')
    return s

def regress(s):
    fn=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name=='_small_egg_pack')
    env={'re':re};exec(compile(ast.Module(body=[fn],type_ignores=[]),'<isolated>','exec'),env)
    f=env[fn.name]
    class Core:
        def find_unit(self,inv,cn,sku,g,now,budget):
            u=inv[0];p=u['p'];return (u['expires_at']-now,u,p,u['grade']) if u['expires_at']>now and (g is None or g==u['grade']) and (budget is None or p<=budget) else None
        def _kst(self,t):return 'KST'
    for name in ('sign','sign_jwt','pay'):
        setattr(Core,name,lambda *a: (_ for _ in ()).throw(AssertionError('wallet forbidden')))
    now=1796793898
    a=dict(sku='G02595b69',grade='C',p=3200,expires_at=1796799577)
    b=dict(a,p=3990,expires_at=1796882489)
    c=dict(sku='g11111111',name='달걀 20구',grade='B',p=4500,expires_at=1796882489)
    q='게시글에서 40구 특란 C급 두 개를 봤어요. 오늘까지인 3,200원짜리가 아직 있나요? 40구는 양이 좀 많은데 더 작은 계란 상품도 있으면 상품명, 수량, 등급, 가격을 알려주세요. 결제서는 발급하지 마세요.'
    def ask(text,inv):
        r=f(text,inv,{},now,'C',None,Core());assert r.get('state')=='input_required' and 'data' not in r and '발급하지 않았습니다' in r['reply'];return r['reply']
    r=ask(q,[a,b]);assert '3,200크레딧' in r and '유효 재고 1개' in r and '작은 포장의' in r and '3,990' not in r
    r=ask(q,[a,c]);assert '20구' in r and '등급 B' in r and '4,500' in r
    r=ask(q,[dict(a,expires_at=now),b]);assert '3,200크레딧' not in r and '일치하는 유효 재고를 확인하지 못했습니다' in r
    assert '3,200크레딧' not in ask(q.replace('3,200','3,201'),[a,b])
    assert '3,200크레딧' not in ask(q.replace('C급','B급'),[a,b])
    assert '3,200크레딧' not in ask(q,[dict(b,p=3200)])
    assert '3,200크레딧' not in ask('40구 특란은 40구 말고 더 작은 포장 계란만 있나요?', [a])
    assert f('40구 특란 C급 3,200원 결제서 부탁합니다',[a],{},now,'C',None,Core()) is None
    return 8

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):return {'ok':False,'error':'invalid mode'}
    s=P.read_text();out=patch(s);tests=regress(out);changed=s!=out
    applied=changed and mode=='apply' and not kit.testing
    if applied:
        Path('data/merchant_switch.packv2bak').write_text(s)
        tmp=Path('data/merchant_switch.packv2tmp');tmp.write_text(out);tmp.replace(P)
    return {'ok':True,'changed':changed,'checks':tests,'applied':applied}
