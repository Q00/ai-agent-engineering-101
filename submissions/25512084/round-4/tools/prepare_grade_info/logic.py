import types
from pathlib import Path

EXTRA = r'''
def _parse_count_units(raw):
    import math
    if not isinstance(raw,dict) or not isinstance(raw.get('units'),list) or raw.get('next_offset') is not None or raw.get('has_more') or raw.get('offset') not in (None,0):
        raise ValueError('unexpected inventory shape')
    rows=raw['units']
    for k in ('total_count','item_count','returned_count'):
        if k in raw and (type(raw[k]) is not int or raw[k]!=len(rows)):raise ValueError('incomplete inventory')
    out={}
    for row in rows:
        unit,sku,g,expiry=(row[k] for k in ('unit','sku','grade','expires_at'))
        if not isinstance(unit,str) or not unit.strip() or unit in out:raise ValueError('invalid unit ID')
        if not isinstance(sku,str) or not _SKU.fullmatch(sku) or not isinstance(g,str) or g.upper() not in ('A','B','C'):raise ValueError('invalid SKU or grade')
        if expiry is not None and (type(expiry) not in (float,int) or not math.isfinite(expiry) or expiry<=0):raise ValueError('invalid expiry')
        out[unit]=(sku.lower(),g.upper(),expiry)
    return out

def _count_snapshot(kit):
    import httpx,time
    url=kit.market.rstrip('/')+'/api/inventory'
    headers={'authorization':'Bearer '+kit.token('shop')}
    with httpx.Client(timeout=4) as c:
        def fetch():
            r=c.get(url,headers=headers);r.raise_for_status();return _parse_count_units(r.json())
        a,b=fetch(),fetch()
    if a!=b:raise ValueError('inventory changed')
    return b,time.time()

def _annotate_counts(lines,snapshot,now):
    counts={}
    for sku,g,expiry in snapshot.values():
        if expiry is None or expiry>now:
            key=(sku,g);counts[key]=counts.get(key,0)+1
    out=[]
    for line in lines:
        sm=re.search(r'\|\s*SKU\s+(G[0-9a-f]{8})\b',line,re.I)
        gm=re.search(r'\|\s*등급\s+([ABC])\b',line,re.I)
        if sm and gm:
            n=counts.get((sm[1].lower(),gm[1].upper()),0)
            if not n:raise ValueError('quoted grade no longer present')
            line+=f' | 유효 재고 {n}개(보류분 포함 가능)'
        out.append(line)
    return out
'''

ANCHOR="    if re.search(r'재고\\s*수량',text):lines.append('위에는 각 등급에서 확인한 한 개의 조건을 표시했으며, 총수량은 확인되지 않았습니다.')"

def patch(src):
    if src.count(ANCHOR)!=1:raise ValueError('unexpected source')
    new="    if re.search(r'재고\\s*수량',text):\n        try:lines=_annotate_counts(lines,*_count_snapshot(kit))\n        except Exception:lines.append('위에는 각 등급에서 확인한 한 개의 조건을 표시했으며, 총수량은 확인되지 않았습니다.')"
    return src.replace(ANCHOR,new)+'\n'+EXTRA

def unit(i,g,e):return {'unit':'u-test-'+str(i),'sku':'Gab7c8b3d','grade':g,'expires_at':e}

def validate(m,kit):
    rows=[unit(1,'B',20),unit(2,'B',None),unit(3,'C',20),unit(4,'C',9)]
    stock=m._parse_count_units({'units':rows})
    assert len(stock)==4 and stock==m._parse_count_units({'units':rows[::-1],'total_count':4})
    invalid=[{'units':[rows[0],rows[0]]},{'units':rows,'next_offset':4},{'units':rows,'total_count':5},{'items':rows},{'units':[unit(5,'C',float('nan'))]},{'units':[unit(5,'D',20)]}]
    for raw in invalid:
        try:m._parse_count_units(raw)
        except (ValueError,KeyError,TypeError):pass
        else:raise AssertionError('accepted bad inventory')
    q='한계란 20구 B등급과 C등급의 현재 재고 수량, 가격과 소비기한을 각각 알려주세요.'
    class Core:
        def answer(self,a,k):
            if k is kit:return {'reply':'single order delegated','data':{'mock':True}}
            try:k.sign_jwt({},'shop')
            except RuntimeError:pass
            else:raise AssertionError('signing allowed')
            g=m._GRADE.search(a['text'])[1]
            return {'reply':f'한계란 20구 | SKU Gab7c8b3d | 등급 {g} | 가격 4000'}
    old=m._count_snapshot
    try:
        m._count_snapshot=lambda _: (stock,10)
        r=m._dispatch({'text':q},kit,Core());assert '유효 재고 2개' in r['reply'] and '유효 재고 1개' in r['reply'] and not r.get('data')
        m._count_snapshot=lambda _: ({},10)
        r=m._dispatch({'text':q},kit,Core());assert '총수량은 확인되지' in r['reply'] and '유효 재고' not in r['reply'] and not r.get('data')
        assert m._dispatch({'text':q+' 5000 이하'},kit,Core())==m._ASK
        assert m._dispatch({'text':'한계란 20구 B등급 한 개 결제할게요'},kit,Core()).get('data')=={'mock':True}
    finally:m._count_snapshot=old
    return 12

def run(args,kit):
    src=patch(Path('data/merchant_grade_info.py').read_text())
    m=types.ModuleType('isolated');exec(compile(src,'grade_count_candidate','exec'),m.__dict__)
    cases=validate(m,kit)
    live=None
    if args.get('live_check') and not kit.testing:
        snapshot,now=m._count_snapshot(kit)
        live={'verified_units':len(snapshot),'unexpired_units':sum(e is None or e>now for _,_,e in snapshot.values())}
    save=bool(args.get('save_candidate') and not kit.testing)
    if save:Path('data/merchant_grade_count_candidate.py').write_text(src,encoding='utf-8')
    return {'ok':True,'cases':cases,'live':live,'saved_candidate':save,'deployed':False}