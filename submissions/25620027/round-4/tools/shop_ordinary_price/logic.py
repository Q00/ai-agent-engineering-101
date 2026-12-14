"""Price each operational grade from price-visible other-shop settlements."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from statistics import median

HOUR=3600
KST=timezone(timedelta(hours=9))
PRIMARY=frozenset(('G08f8a849','Gab7c8b3d','G02f9f99c','G159be1f8','G82c2dc86',
                   'G045659e8','G6e208aec','G3c4127d8','G5c96ee78'))
GRADES=('A','B','C')
MARKER='market-grade-policy.json'
REFS='market-grade-policy-refs.json'
EXACT_AMOUNT=re.compile(r'(?<![\d,])([0-9][0-9,]*)\s*(원|credits|크레딧)(?=\s|$|[.,!?]|(?:에|으로|짜리|만|을|를|과|와|이나|이나요|하고)(?:\s|$))',re.I)
LIMIT_AMOUNT=re.compile(r'이하|이내|미만|최대|예산|한도|넘지|보다\s*싸|under|at\s*most',re.I)


def shop_key(value):
    return str(value or '').strip().rstrip('/').casefold()


def references(events, aliases, at):
    own={'sungjinho',*(shop_key(url) for url in aliases)}
    short,day=defaultdict(list),defaultdict(list)
    for event in events:
        if event.get('round')!=4 or event.get('kind')!='settle':
            continue
        stamp=event['ts']
        if not at-24*HOUR<=stamp<at:
            continue
        body=event.get('data') or {}
        sku,grade,amount=body.get('sku'),body.get('grade'),body.get('amount')
        shop=shop_key(body.get('shop') or body.get('seller'))
        if (sku not in PRIMARY or grade not in GRADES or type(amount) is not int or amount<=0
                or not shop or shop in own or body.get('sealed')):
            continue
        day[(sku,grade)].append(amount)
        if stamp>=at-6*HOUR:
            short[(sku,grade)].append(amount)
    result={}
    for sku in sorted(PRIMARY):
        grades={}
        for grade in GRADES:
            old,recent=day[(sku,grade)],short[(sku,grade)]
            chosen=recent if len(recent)>=5 else old
            grades[grade]={'target':int(median(chosen)) if chosen else None,
                           'n6':len(recent),'n24':len(old),
                           'window':6 if len(recent)>=5 else 24 if old else None}
        result[sku]=grades
    return result


def reference_frame(root, now):
    try:
        config=json.loads((root/MARKER).read_bytes())
        frame=json.loads((root/REFS).read_bytes())
        if (config.get('enabled') is True and frame.get('complete') is True
                and type(frame.get('effective_at')) is int and 0<=now-frame['effective_at']<=HOUR+600):
            return frame
    except (OSError,TypeError,ValueError,AttributeError):
        pass
    return None


def requested_amount(request):
    exact=request.get('exact_price')
    if exact is not None:
        return exact
    text=str(request.get('intent_text') or request.get('text') or '')
    group=(request.get('scope') or {}).get('groups', request.get('groups') or [])
    if len(group)>1 or LIMIT_AMOUNT.search(text):
        return None
    amounts={int(value.replace(',','')) for value,_ in EXACT_AMOUNT.findall(text)}
    return next(iter(amounts)) if len(amounts)==1 else None


def economic_target(goal, fallback, floor, owner, catalog):
    target=goal if type(goal) is int and goal>0 else fallback
    if not all(type(x) is int and x>0 for x in (target,floor,catalog)):
        return None,'no_reference'
    cap=min(catalog,owner) if type(owner) is int and owner>0 else catalog
    if floor>cap:
        return None,'floor_above_owner_cap' if type(owner) is int and floor>owner else 'floor_above_catalog_cap'
    amount=min(cap,max(target,floor))
    if floor>target:
        return amount,'grade_floor_over_target'
    return amount,'market_grade' if goal is not None else 'current_auto'


def grade_override(row, request, fees, quotation, floor_amount):
    sku,grade=row.get('sku'),row.get('grade')
    if sku not in PRIMARY or grade not in GRADES or quotation.get('approved_below_cost') or quotation.get('reference')=='food_clearance':
        return False,None
    frame=reference_frame(Path('state'),fees['now'])
    if frame is None:
        return False,None
    ref=frame['refs'].get(sku,{}).get(grade,{})
    goal=ref.get('target')
    fallback=quotation.get('auto_market_target')
    floor=floor_amount(row,quotation,fees)
    caps=[quotation.get(key) for key in ('owner_requested','owner_ceiling')]
    caps=[value for value in caps if type(value) is int and value>0]
    owner=min(caps,default=None)
    amount, reason=economic_target(goal,fallback,floor,owner,row.get('list_price'))
    if reason=='no_reference':
        return False,None
    if amount is None or requested_amount(request) not in (None,amount):
        return True,None
    reference={'market_grade':'market_grade_median','current_auto':'market_grade_auto',
               'grade_floor_over_target':'market_grade_floor'}[reason]
    return True,{**quotation,'price':amount,'floor':floor,'economic_floor':floor,'grade_floor':floor,
                  'ceiling':amount,'grade_ceiling':amount,'grade_eligible':True,'reference':reference,'note':''}

import json,re
from pathlib import Path
from functools import lru_cache

def market_floor_evidenced(row, request, floor, now):
    state=Path('state')
    try:
        flag=json.loads((state/'ordinary-floor-p1.json').read_bytes())
        if not isinstance(flag,dict) or flag.get('enabled') is not True:
            return False
        book=json.loads((state/'c-prevention-market.json').read_bytes())
        at=book['p1_settled_at']
        if type(at) is not int or not 0<=now-at<=900:
            return False
        terms=str(request.get('text') or '')
        if request.get('exact_price') not in (None,floor):
            return False
        for amount in re.findall(r'(?<![\d,])([\d,]+)\s*(?:원|credits|크레딧)',terms,re.I):
            if int(amount.replace(',',''))!=floor:
                return False
        rows=book['p1_settled_prices'].get(row['sku'],{}).get(row['grade'],[])
        return any(type(ts) in (int,float) and now-86400<ts<=now and type(price) is int and price>=floor
                   for ts,price in rows)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return False


@lru_cache(maxsize=4)
def p1_172_inputs(snapshot_key):
    state=Path('state')
    try:
        registry=json.loads((state/'p1-172-unit-prices.json').read_bytes())
    except (OSError,ValueError):
        registry={}
    submitted={}
    path=state/'p1-172-receipt-candidates.jsonl'
    try:
        with path.open('rb') as stream:
            for line in stream:
                try:
                    row=json.loads(line)
                    for entry in row.get('proofs',[]):
                        submitted[entry['unit']]=entry
                except (ValueError,KeyError,TypeError,AttributeError):
                    continue
    except OSError:
        pass
    return registry,submitted


def p1_172_unit(row,now):
    state=Path('state')
    paths=[state/name for name in ('p1-172-unit-prices.json','p1-172-receipt-candidates.jsonl')]
    keys=[]
    for path in paths:
        try:
            info=path.stat()
            keys.append((str(path.resolve()),info.st_mtime_ns,info.st_size))
        except OSError:
            keys.append(None)
    if not any(keys):
        return 'ordinary',None
    book,pending=p1_172_inputs(tuple(keys))
    uid=row.get('unit')
    prices=book.get('prices') if isinstance(book,dict) else None
    verified=prices.get(uid) if isinstance(prices,dict) else None
    hint=pending.get(uid)
    candidate=verified or hint
    keys=('sku','grade','cost')
    if candidate is None:
        return 'ordinary',None
    if not isinstance(candidate,dict) or any(candidate.get(k)!=row.get(k) for k in keys):
        return 'pending',None
    if (not verified or book.get('complete') is not True or type(book.get('at')) is not int
            or not 0<=now-book['at']<=300):
        return 'pending',None
    return 'proved',verified


def exact_p1_price(row,request,fees,quotation,floor_amount,proof):
    floor=proof.get('price')
    requested=request.get('exact_price')
    if (type(floor) is not int or not 0<row['cost']<floor<=row['list_price']
            or floor<floor_amount(row,quotation,fees) or requested not in (None,floor)):
        return None
    return {**quotation,'price':floor,'floor':floor,'grade_floor':floor,'economic_floor':floor,
            'ceiling':floor,'grade_ceiling':floor,'grade_eligible':True,
            'reference':'p1_172_exact_received_floor','note':''}


GAP_PERCENT=110


def floor_gap(row,q,low,high,explicit,floor_amount,fees):
    """A/B unit whose cost floor is above its ceiling: 'attach' (sell at the floor),
    'over_cap' (owner cap exceeded by more than 10%: stay unpriced) or None (not this case)."""
    if (explicit or row.get('grade') not in ('A','B') or not 0<high<low<=row['list_price']
            or low<floor_amount(row,q,fees)):
        return None
    caps=[v for v in (q.get('owner_requested'),q.get('owner_ceiling')) if type(v) is int and v>0]
    if not caps:
        return 'attach'
    if q.get('reference')!='owner_cap_below_floor' or q.get('owner_ceiling')!=high:
        return None
    return 'attach' if low*100<=high*GAP_PERCENT else 'over_cap'


def named_price_ok(request,floor):
    if request.get('exact_price') not in (None,floor):
        return False
    for amount in re.findall(r'(?<![\d,])([\d,]+)\s*(?:원|credits|크레딧)',str(request.get('text') or ''),re.I):
        if int(amount.replace(',',''))!=floor:
            return False
    return True


def floor_gap_reason(row,book,fees,quote,market_trial_price,floor_amount):
    """Reader for monitors: why an A/B unit has (or lacks) a floor-gap price.  Does not price."""
    q=quote({**row,'food':row.get('kind')=='food'},book,fees,None,True)
    q=market_trial_price(row,q,fees)
    low=q.get('grade_floor',q.get('floor'));high=q.get('grade_ceiling',row.get('list_price'))
    if type(low) is not int or type(high) is not int:return None
    high=min(high,row['list_price'])
    explicit=q.get('approved_below_cost') or q.get('reference')=='food_clearance'
    if not explicit and not q.get('grade_eligible',True):
        low=floor_amount(row,q,fees)
    if 0<low<=high:return None
    kind=floor_gap(row,q,low,high,explicit,floor_amount,fees)
    return {'attach':'floor_price_below_cap_gap','over_cap':'floor_over_owner_cap_10pct'}.get(kind)


def ordinary_price(row,request,book,fees,quote,bargain,previous,sold,market_trial_price,floor_amount,tier_target):
    q=quote({**row,'food':row.get('kind')=='food'},book,fees,None,True)
    selected,override=grade_override(row,request,fees,q,floor_amount)
    if selected:
        return override
    mode,proof=p1_172_unit(row,fees['now'])
    if mode=='proved':
        return exact_p1_price(row,request,fees,q,floor_amount,proof)
    pending=mode=='pending'
    if not pending:
        q=market_trial_price(row,q,fees)
    low=q.get('grade_floor',q.get('floor'));high=q.get('grade_ceiling',row.get('list_price'))
    if type(low) is not int or type(high) is not int:return None
    high=min(high,row['list_price'])
    explicit=q.get('approved_below_cost') or q.get('reference')=='food_clearance'
    if pending:
        if row.get('grade') not in ('A','B') or explicit or not q.get('grade_eligible',True):
            return None
        low=max(low,floor_amount(row,q,fees))
        for cap in (q.get('owner_requested'),q.get('owner_ceiling')):
            if type(cap) is int and cap>0:
                high=min(high,cap)
        if not 0<low<=high:
            return None
    if not explicit and not q.get('grade_eligible',True):
        low=floor_amount(row,q,fees)
        q={**q,'price':min(high,q.get('owner_requested') or high),'grade_eligible':True}
    if not 0<low<=high:
        if (not explicit and q.get('reference')=='owner_cap_below_floor'
                and row.get('grade') in ('A','B') and type(q.get('owner_ceiling')) is int
                and q['owner_ceiling']==high and 0<high<low<=row['list_price']
                and low>=floor_amount(row,q,fees)
                and market_floor_evidenced(row,request,low,fees['now'])):
            return {**q,'price':low,'floor':low,'grade_floor':low,'economic_floor':low,
                    'ceiling':low,'grade_eligible':True,'reference':'p1_market_evidenced_floor','note':''}
        if floor_gap(row,q,low,high,explicit,floor_amount,fees)=='attach' and named_price_ok(request,low):
            return {**q,'price':low,'floor':low,'grade_floor':low,'economic_floor':low,
                    'ceiling':low,'grade_eligible':True,'reference':'floor_price_below_cap_gap','note':''}
        return None
    if explicit:
        return {**q,'price':max(low,min(high,q['price'])),'floor':low,'ceiling':high,'note':''}
    target=q['price']
    if row['grade']=='C' and row['sku'] in sold and row.get('kind')=='food':
        tier=tier_target(row,fees['now'])
        if tier is not None:target=max(low,min(high,target,tier))
    text=str(request.get('text') or '')
    if not re.search(r'사고|살게|살\s*수|가능할까요|주실|맞춰|네고|할인|깎|까지|구매하|결제할|부탁드립니다',text):
        text=re.sub(r'[\d,]+\s*(?:원|credits|크레딧)','',text,flags=re.I)
    t={**request,'text':text}
    if t.get('returning_verified') is True and not re.search(r'(?:지난|재방문|단골)',text):
        t['discount']=True
    prior=next((u for u in (previous or {}).get('rows',[]) if u.get('sku')==row['sku']
                and u.get('grade')==row['grade'] and type(u.get('price')) is int and low<=u['price']<=high),{})
    decision=bargain({**q,'price':target,'floor':low,'ladder':target},prior,row,t,False)
    raw=decision['price'];value=max(low,min(high,target,raw))
    note=decision.get('note','') if value==raw and decision.get('kind')!='list' else ''
    if pending and request.get('exact_price') not in (None,value):
        return None
    return {**q,'price':value,'floor':low,'economic_floor':floor_amount(row,q,fees),'ceiling':high,'note':note}

def run(args,kit):
    return {'policy':'ordinary unchanged quote price'}
