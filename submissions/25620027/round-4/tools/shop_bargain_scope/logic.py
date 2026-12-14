from copy import deepcopy
from pathlib import Path
import runpy
import re

def load_module(name):
    return runpy.run_path(str(Path(__file__).resolve().parent.parent/name/'logic.py'))

def positive(v):
    return type(v) is int and v > 0

def fulfill(text,call,kit,native,saved,ceiling,load):
    scoped=load('shop_scoped_bids')['terms_for']
    def original(): return ceiling(text,call,kit,native,scoped)
    req=call.get('request') or {}
    prior=(call.get('previous') or {}).get('rows') or []
    rows=prior or saved or []
    if not rows or any(not isinstance(r,dict) or not r.get('sku') for r in rows): return original()
    skus={r['sku'] for r in rows}
    if len(skus)!=1: return original()
    sku=next(iter(skus))
    groups=req.get('groups') or (req.get('scope') or {}).get('groups') or call.get('groups') or []
    if len(groups)>1 or (groups and sku not in groups[0]): return original()
    if re.search(r'말고|제외|취소|빼고|안\s*살|필요\s*없',text or ''): return original()
    items=call.get('items') or {}
    units=[u for u in call.get('units',[]) if u.get('sku')==sku]
    if not units: return original()
    parse=load('shop_bargain')['terms']
    context=load('shop_context_bids')['context_terms']
    terms=context(text,sku,items,parse,rows,None) or {}
    bids={g:p for g,p in (terms.get('grade_bids') or {}).items() if g in ('A','B','C') and positive(p)}
    if not (positive(terms.get('bid')) or bids): return original()
    local=deepcopy(call)
    r=local.setdefault('request',{})
    r.setdefault('scope',{})['groups']=[[sku]]
    r['scope'].pop('missing_hints',None)
    for obj in (local,r):
        obj['groups']=[[sku]]
        obj.pop('missing_hints',None)
    def checked(source,s,itemset,parser):
        if source==text and s==sku: return terms
        return scoped(source,s,itemset,parser)
    grades={u.get('grade') for u in units}
    preferred=None
    if len(bids)>=2:
        if {'A','B'}<=bids.keys(): preferred='A' if 'A' in grades else 'B'
        elif {'B','C'}<=bids.keys() and 'B' in grades: preferred='B'
    if preferred: r['grade']=preferred
    result=ceiling(text,local,kit,native,checked)
    def priced(res):
        return [v for v in (res.get('rows') or []) if v.get('sku')==sku and positive(v.get('price'))]
    if preferred=='A' and 'B' in grades and not priced(result) and not any(result.get(k) for k in ('data','checkout','checkout_jwt','artifact','artifacts')):
        local['request']['grade']='B'
        result=ceiling(text,local,kit,native,checked)
    lines=result.get('lines')
    output=priced(result)
    if isinstance(lines,list) and output and not any(re.search(r'수락|최저가',str(line)) for line in lines):
        eligible=[v['price'] for v in output if positive(terms.get('bid')) or v.get('grade') in bids]
        if eligible: return dict(result,lines=lines+[f'현재 이 등급의 시세 기준 최저가 {min(eligible)} credits'])
    return result

def run(args,kit):
    call=args['call']
    return fulfill(args['text'],call,kit,load_module('shop_fulfill')['run'],args.get('saved'),load_module('shop_checkout_ceiling')['_fulfill'],load_module)
