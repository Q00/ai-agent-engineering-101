from pathlib import Path
import os
P=Path('data/merchant_grade_info.py')
ADD=r'''

# RICE_CATEGORY_READ_V1
_rice_category_previous = run
_RICE_CATEGORY_NAMES = {'g3c4127d8':'2026년 햅쌀 국산 백미 소포장 2kg','g08f8a849':'독도사랑 새청무 2026년산 햅쌀 5kg'}

def _rice_category_request(q):
    if len(q)>480 or _SKU.search(q) or re.search(r'[0-9０-９]|말고|제외|빼고|이하|이상|예산|특가|임박|환불|반품|계란|두부|김치|새청무|등급별|와\s*함께|주문\s*(?:해|부탁)|사겠|살게|살래|구매\s*(?:하겠|할|해|합니다|부탁)|결제\s*(?:하겠|할|해)',q):return False
    if not re.search(r'(?:현재\s*)?(?:판매\s*가능한\s*)?쌀\s*(?:상품(?:을|의)?|재고|전체|종류)',q):return False
    if not re.search(r'알려|안내|조회|확인|목록',q):return False
    marker=r'(?:서명\s*)?(?:결제서(?:\s*나\s*JWT)?|JWT)(?:를|는|은)?\s*(?:발급하거나\s*보내지|발급하지|보내지)\s*(?:말아\s*주세요|마세요|마십시오)'
    if not re.search(marker,q,re.I):return False
    return not re.search(r'결제서|JWT|체크아웃|checkout|그리고|및\s*다른',re.sub(marker,'',q,flags=re.I),re.I)

def _rice_category_info(kit,core):
    try:
        inv=core.fetch_inv(kit)
        snapshot,now=_count_snapshot(kit)
        if _parse_count_units({'units':inv})!=snapshot:raise ValueError('inventory changed')
        groups={}
        for row in inv:
            uid=row['unit']
            sku,g,e=snapshot[uid]
            if sku not in _RICE_CATEGORY_NAMES or (e is not None and e<=now):continue
            hit=core.find_unit([row],{},sku,g,now)
            if not hit or hit[1].get('unit')!=uid or hit[3]!=g or type(hit[2]) is not int or hit[2]<=0:raise ValueError('invalid price')
            k=(sku,g,e,hit[2]);groups[k]=groups.get(k,0)+1
        if len(groups)>30:raise ValueError('too many groups')
        lines=[f'현재 확인한 쌀 유효 재고는 총 {sum(groups.values())}포입니다. 결제서 발급으로 보류된 재고가 포함될 수 있습니다. 날짜·시각은 한국시간(KST)입니다.']
        for sku,name in _RICE_CATEGORY_NAMES.items():
            keys=sorted((k for k in groups if k[0]==sku),key=lambda k:(float('inf') if k[2] is None else k[2],k[1],k[3]))
            if not keys:continue
            lines.append(f'{name} | SKU G{sku[1:]}')
            for k in keys:
                _,g,e,p=k
                if e is None:shelf='소비기한 미표기'
                else:
                    h,m=divmod(int((e-now)//60),60)
                    d,h=divmod(h,24)
                    left=(f'{d}일 ' if d else '')+f'{h}시간 {m}분'
                    shelf=f'소비기한 {core._kst(e)} (약 {left} 남음)'
                lines.append(f'• {g}등급 | 1포 {p:,}크레딧 | {groups[k]}포 | {shelf}')
        lines.append('요청대로 결제서나 JWT는 발급하지 않았습니다.')
        return {'reply':'\n'.join(lines),'state':'input_required'}
    except Exception:return {'reply':'현재 쌀 재고를 정확히 확인하지 못했습니다. 잠시 뒤 다시 문의해 주세요. 결제서나 JWT는 발급하지 않았습니다.','state':'input_required'}

def run(args,kit):
    if not _rice_category_request(str(args.get('text') or '')) or args.get('data'):
        return _rice_category_previous(args,kit)
    try:core=_core()
    except Exception:return dict(_WAIT)
    result=_rice_category_info(_ReadKit(kit),core)
    try:
        if not getattr(kit,'testing',False):core._log_talk(args,result)
    except Exception:pass
    return result
'''
Q='안녕하세요. 현재 판매 가능한 쌀 상품을 알려주실 수 있나요? 확인 가능한 상품별로 이름·규격·SKU, 가격, 등급, 판매 가능 수량, 소비기한 날짜·시각과 남은 시간을 부탁드립니다. 저는 재고를 조회하는 중이라 지금 구매하지 않습니다. 서명 결제서나 JWT를 발급하거나 보내지 말아 주세요.'
def verify(src):
    import re
    from types import SimpleNamespace as S
    env={'run':lambda a,k:{'fallback':True},'re':re,'_SKU':re.compile(r'G[0-9a-f]{8}',re.I),'_ReadKit':lambda k:k,'_parse_count_units':lambda b:{r['unit']:(r['sku'].lower(),r['grade'],r['expires_at']) for r in b['units']}}
    inv=[dict(unit=u,sku=s,grade=g,expires_at=e,price=p) for u,s,g,e,p in [('a','G3c4127d8','C',5000,3100),('b','G3c4127d8','C',95000,3600),('c','G3c4127d8','B',95000,4490),('d','G08f8a849','C',95000,12490),('x','G08f8a849','C',900,12900),('y','G02595b69','C',95000,3990)]]
    core=S(fetch_inv=lambda k:inv,find_unit=lambda a,*rest:(1,a[0],a[0]['price'],a[0]['grade']),_kst=lambda x:'KST')
    env['_core']=lambda:core
    env['_count_snapshot']=lambda k:(env['_parse_count_units']({'units':inv}),1000)
    exec(compile(ADD,'<rice>','exec'),env)
    r=env['run']({'text':Q},S(testing=True));text=r['reply']
    assert not r.get('data') and '총 4포' in text and all(x in text for x in ('3,100','3,600','4,490','12,490','G08f8a849','약')) and '3,990' not in text
    for q in ('쌀 상품 구매할게요',Q+' G3c4127d8',Q+' 계란도',Q+' 결제서 주세요',Q+' 4,000크레딧 이하'):
        assert env['run']({'text':q},None).get('fallback')
    assert env['run']({'text':Q,'data':{'buy':True}},None).get('fallback')
    env['_count_snapshot']=lambda k:({},1000)
    assert '확인하지 못했습니다' in env['run']({'text':Q},S(testing=True))['reply']
    compile(src,str(P),'exec')

def run(args,kit):
    mode=args.get('mode','dry_run')
    if mode not in ('dry_run','apply'):return {'ok':False,'error':'invalid mode'}
    if getattr(kit,'testing',False):
        verify('def run(args,kit):pass'+ADD);return {'ok':True,'selftest':True}
    s=P.read_text(); already='# RICE_CATEGORY_READ_V1' in s
    if any(k not in s for k in ('def _count_snapshot','def _parse_count_units','class _ReadKit','def run','def _core')):return {'ok':False,'error':'unexpected source'}
    new=s if already else s+ADD
    verify(new)
    if mode=='apply' and not already:
        if P.read_text()!=s:return {'ok':False,'error':'source changed'}
        P.with_suffix('.rice_category.bak').write_text(s)
        t=P.with_suffix('.rice_category.tmp');t.write_text(new);os.replace(t,P)
    return {'ok':True,'selftest':True,'already':already,'applied':mode=='apply' and not already}
