from copy import deepcopy
from threading import RLock
import runpy
from pathlib import Path

_LOCK=RLock()
FIELDS={'bid','grade_bids','upgrade_a','compare_b','b_alternative','bc_compare','a_inquiry_with_b_fallback'}
class UnsafePrice(Exception): pass

def module(name):
    return runpy.run_path(str(Path(__file__).resolve().parent.parent/name/'logic.py'))

def pos(x): return type(x) is int and x>0

def fulfill(text,call,kit,native_run):
    return _fulfill(text,call,kit,native_run,module('shop_scoped_bids')['terms_for'])

def _fulfill(text,call,kit,native_run,scoped):
    call=deepcopy(call)
    r=call.setdefault('request',{})
    source=text or r.get('text','')
    items=call.get('items') or {}
    units=call.get('units') or []
    context=call.get('_ceiling_units',units) or []
    glob=native_run.__globals__
    with _LOCK:
        original=glob['load']
        quote=original('shop_quote'); bargain=original('shop_bargain')
        parse=bargain['terms']; decide=bargain['decide']; stamp=quote['stamp']
        for k,v in parse(r.get('text','')).items():
            if k not in FIELDS: r.setdefault(k,v)
        for obj in (call,r):
            for k in FIELDS: obj.pop(k,None)
            if isinstance(obj.get('bid_terms'),dict): obj['bid_terms']={k:v for k,v in obj['bid_terms'].items() if k not in FIELDS}
        r['text']=''
        now=stamp(call.get('now')); deadline=stamp(r.get('deadline'))
        if deadline is None and r.get('need_hours') is not None: deadline=now+float(r['need_hours'])*3600
        agent=r.get('agent_trade_verified') is True
        book=call.get('price_book') or {}
        def food(u): return quote['food'](u) or u.get('kind') in ('food','fresh','perishable','식품','신선식품')
        def lp(u):
            vals=[v for v in (u.get('list_price'),(items.get(u['sku']) or {}).get('list_price')) if pos(v)]
            return min(vals) if vals else 0
        def floor(u):
            b=(u['cost']*(104 if u['grade']=='B' and not food(u) else 102)+99)//100
            return b+((b+99)//100+210 if agent else 0)
        def eligible(u):
            if not u.get('sku') or not u.get('unit') or u.get('grade') not in ('A','B','C') or type(u.get('cost')) is not int or u['cost']<0: return False
            e=stamp(u.get('expires_at'))
            return not ((e is not None and (e<=now or (deadline is not None and e<deadline))) or (food(u) and e is None and deadline is not None))
        def evidence(group,key):
            row=((group.get(key) or {}).get('B') or {})
            m=row.get('median_credits',row.get('median')); n=row.get('samples')
            return m if pos(m) and type(n) is int and n>=3 else None
        def static(u):
            p=lp(u)
            if u['grade']!='C': return p
            s=u['sku']; item=items.get(s) or {}
            bs=[floor(b) for b in context if b.get('sku')==s and b.get('grade')=='B' and eligible(b) and lp(b)>=floor(b)]
            ref=min(bs) if bs else evidence(book.get('sku') or book.get('values') or {},s) or evidence(book.get('category') or book.get('by_category') or {},u.get('category') or item.get('category')) or (p*65+99)//100
            return min(p,ref)
        bounds={}; floors={}; safe=[]
        for u in units:
            if eligible(u):
                cap=static(u); f=floor(u)
                if cap>0 and cap>=f:
                    key=(u['sku'],u['unit']); bounds[key]=cap; floors[key]=f; safe.append(u)
        call['units']=safe
        for key,old in [('sku','values'),('category','by_category')]:
            if key in book and old not in book:
                book[old]={s:{g:dict(v,median_credits=v.get('median_credits',v.get('median'))) for g,v in grades.items() if isinstance(v,dict)} for s,grades in book[key].items()}
        prev=call.get('previous') or {}
        def clean(row):
            if not isinstance(row,dict) or not pos(row.get('price')): return
            cap=bounds.get((row.get('sku'),row.get('unit')))
            if cap is None: row.pop('price',None)
            else: row['price']=min(row['price'],cap)
        for row in prev.get('rows') or []: clean(row)
        clean(prev.get('sticky')); clean(r.get('sticky'))
        observed={}
        def guarded(q,prior,u,req,alternative):
            key=(u.get('sku'),u.get('unit'))
            cap=min([bounds.get(key,0)]+[q[k] for k in ('price','ladder') if type(q.get(k)) is int]); f=max(q['floor'],floors.get(key,0))
            observed[(key,bool(alternative))]=(f,cap)
            local=dict(req)
            req['discount']=True
            if cap<=0 or f>cap: return {'price':None}
            prior=dict(prior or {})
            old=prior.get('price')
            if pos(old): prior['price']=min(old,cap)
            for k in FIELDS: local.pop(k,None)
            terms=scoped(source,u['sku'],items,parse) or {}
            local.update({k:v for k,v in terms.items() if k in FIELDS})
            gb=local.get('grade_bids') or {}
            if gb: local['bid']=gb.get(u['grade'])
            if local.get('qty',1)>1 and not gb and pos(old) and local.get('bid')==local['qty']*old: local['bid']=prior['price']
            bid=local.get('bid'); local.setdefault('bid',None)
            if u['grade']=='A' and local.get('upgrade_a') and pos(bid) and bid<cap: return {'price':None}
            high=pos(bid) and bid>cap
            if high:
                for k in FIELDS: local.pop(k,None)
                local.update(bid=None,discount=False)
            q=dict(q,price=cap,ladder=cap,floor=f)
            d=dict(decide(q,{} if high else prior,u,local,alternative))
            a=d.get('price')
            if high: return {'price':cap,'kind':'list'}
            if not alternative and pos(prior.get('price')) and not bid and not local.get('discount'): a=max(f,prior['price'])
            d['price']=min(a,cap) if type(a) is int and a>=f else None
            return d
        class CheckedKit:
            def __getattr__(self,k): return getattr(kit,k)
            def sign_jwt(self,payload,role):
                seen=set()
                def check(obj,sku=None,price=None):
                    if isinstance(obj,list):
                        return sum(check(x,sku,price) for x in obj)
                    if not isinstance(obj,dict): return 0
                    item=obj.get('item'); explicit=obj.get('sku')
                    if isinstance(item,dict): item=item.get('sku')
                    if item is not None and not isinstance(item,str): raise UnsafePrice()
                    if item is not None and explicit is not None and item!=explicit: raise UnsafePrice()
                    sku=item if item is not None else explicit if explicit is not None else sku
                    price=next((obj[k] for k in ('price','price_credits','credits') if k in obj),price)
                    uid=obj.get('unit',obj.get('unit_id'))
                    ids=obj.get('units')
                    if uid is not None: ids=[uid]
                    if ids is not None:
                        if not isinstance(ids,list) or not ids: raise UnsafePrice()
                        total=0
                        for x in ids:
                            if isinstance(x,dict): total+=check(x,sku,price); continue
                            if not isinstance(sku,str) or type(x) not in (str,int) or not pos(price): raise UnsafePrice()
                            key=(sku,x)
                            # A main quote takes precedence; alternatives use their own observation.
                            pair=observed.get((key,False),observed.get((key,True)))
                            if key in seen or key not in bounds or pair is None or not pair[0]<=price<=pair[1]: raise UnsafePrice()
                            seen.add(key); total+=1
                        if isinstance(obj.get('qty'),int) and obj['qty']!=total: raise UnsafePrice()
                        return total
                    return sum(check(v,sku,price) for k,v in obj.items() if k!='item')
                if not check(payload): raise UnsafePrice()
                return kit.sign_jwt(payload,role)
        def load(name):
            if name=='shop_bargain': return dict(bargain,decide=guarded)
            return original(name)
        glob['load']=load
        try:
            return native_run(call,CheckedKit())
        except UnsafePrice:
            return {'reply':'선택한 단위 모두에 적용할 수 있는 안전한 단가를 확인하지 못했습니다. 수량을 줄이거나 품목별로 다시 견적을 요청해 주세요.','state':'input_required'}
        finally:
            glob['load']=original

def run(args,kit):
    return fulfill(args.get('text',''),args['call'],kit,module('shop_fulfill')['run'])
