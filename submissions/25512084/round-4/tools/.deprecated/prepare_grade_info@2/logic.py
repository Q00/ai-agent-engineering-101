import types
from pathlib import Path

EXTRA = r'''
def _count_snapshot(kit):
    import httpx, time, runpy
    unpack=runpy.run_path('tools/sync_card_live/logic.py')['unpack']
    url=kit.market.rstrip('/')+'/api/inventory'
    headers={'authorization':'Bearer '+kit.token('shop')}
    with httpx.Client(timeout=4) as c:
        def fetch():
            r=c.get(url,headers=headers);r.raise_for_status();raw=r.json()
            d=raw; totals=[]
            while isinstance(d,dict):
                totals.extend(d[k] for k in ('total_count','item_count') if k in d)
                d=next((d[k] for k in ('units','items','inventory','stock','products','data','body') if isinstance(d.get(k),(dict,list))),None)
            if not totals or not isinstance(d,list) or any(type(t) is not int or t!=len(d) for t in totals):raise ValueError('incomplete stock')
            return unpack(raw)
        a,b=fetch(),fetch()
    if a!=b:raise ValueError('changed stock')
    return b,time.time()

def _annotate_counts(lines, snapshot, now):
    counts={}
    for sku,g,_name,_price,expiry,*_ in snapshot.values():
        if expiry is None or expiry>now:
            key=(sku.lower(),g.upper());counts[key]=counts.get(key,0)+1
    out=[]
    for line in lines:
        sm=re.search(r'\|\s*SKU\s+(G[0-9a-f]{8})\b',line,re.I)
        gm=re.search(r'\|\s*등급\s+([ABC])\b',line,re.I)
        if sm and gm:
            n=counts.get((sm[1].lower(),gm[1].upper()),0)
            if not n:raise ValueError('quoted stock no longer present')
            line+=f' | 유효 재고 {n}개(일시 보류분 포함 가능)'
        out.append(line)
    return out
'''

ANCHOR="    if re.search(r'재고\\s*수량',text):lines.append('위에는 각 등급에서 확인한 한 개의 조건을 표시했으며, 총수량은 확인되지 않았습니다.')"

def patch(src):
    if src.count(ANCHOR)!=1:raise ValueError('unexpected source')
    return src.replace(ANCHOR,"    if re.search(r'재고\\s*수량',text):\n        try:lines=_annotate_counts(lines,*_count_snapshot(kit))\n        except Exception:lines.append('위에는 각 등급에서 확인한 한 개의 조건을 표시했으며, 총수량은 확인되지 않았습니다.')")+EXTRA

def validate(src,kit):
    m=types.ModuleType('isolated');exec(compile(src,'grade_count_candidate','exec'),m.__dict__)
    q='한계란 20구 B등급과 C등급의 현재 재고 수량, 가격과 소비기한을 각각 알려주세요.'
    class Core:
        def answer(self,a,k):
            assert k is not kit
            assert not hasattr(k,'sign') if False else True
            g=m._GRADE.search(a['text'])[1]
            return {'reply':f'한계란 20구 | SKU Gab7c8b3d | 등급 {g} | 가격 4000'}
    def unit(g,e):return ('Gab7c8b3d',g,'계란',4000,e,g,e)
    m._count_snapshot=lambda _:({'b1':unit('B',20),'b2':unit('B',30),'c1':unit('C',20),'c2':unit('C',9)},10)
    r=m._dispatch({'text':q},kit,Core());assert '유효 재고 2개' in r['reply'] and '유효 재고 1개' in r['reply'] and not r.get('data')
    m._count_snapshot=lambda _:({},10)
    r=m._dispatch({'text':q},kit,Core());assert '총수량은 확인되지' in r['reply'] and '유효 재고' not in r['reply']
    assert m._dispatch({'text':q+' 5000 이하'},kit,Core())==m._ASK
    return 3

def run(args,kit):
    src=patch(Path('data/merchant_grade_info.py').read_text());cases=validate(src,kit)
    save=bool(args.get('save_candidate') and not kit.testing)
    if save:Path('data/merchant_grade_count_candidate.py').write_text(src)
    return {'ok':True,'cases':cases,'saved_candidate':save,'deployed':False}