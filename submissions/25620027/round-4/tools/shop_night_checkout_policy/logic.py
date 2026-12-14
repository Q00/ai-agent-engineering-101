import math,re
from statistics import median

# A meal description does not itself request expiry at midnight or at dinner time.
USE_TIME=re.compile(r'저녁\s*반찬(?:으로|용)|오늘(?:은|도)?\s*먹(?:을|는|으려고)|바로\s*(?:먹|쓸)')
HARD_LIFE=re.compile(r'\d+\s*(?:일|시간)\s*(?:이상|넘|보다\s*길)|(?:유통기한|소비기한|기한).{0,14}(?:최소|이후|까지|필요)|(?:내일|모레|저녁|점심|아침)\s*까지|(?:최소|적어도)\s*\d+\s*(?:시간|일)')
ASKED_AMOUNT=re.compile(r'([\d,]+)\s*(?:원|credits|크레딧)\s*(?:짜리|에\s*(?:사는|결제|가능|살|사면)|으로\s*(?:구매|결제))',re.I)
DO_NOT_ISSUE=re.compile(r'(?:결제서|체크아웃|checkout(?:_jwt)?).{0,17}(?:보내\s*지\s*(?:말|마)|발급하\s*지\s*(?:말|마)|필요\s*없)',re.I)
PRICE_ONLY=re.compile(r'(?:가격|상품명)만\s*(?:알|확인)',re.I)
WANTS_CHECKOUT=re.compile(r'(?:결제서|체크아웃|checkout(?:_jwt)?).{0,65}(?:부탁|주세요|보내\s*주)',re.I)
NIGHT_END=1795828800


def preview_only(text):
    return bool(DO_NOT_ISSUE.search(text) or PRICE_ONLY.search(text) and not WANTS_CHECKOUT.search(text))


WEEKEND_FOR_OTHER_E=re.compile(r'(?:이랑|랑|하고|와|과)\s*(?:이번\s*)?주말\s*[가-힣]{1,6}\s*(?:에|용으로|용)\s*'
                               r'(?:가져\s*갈|챙겨\s*갈|마실|쓸)\s*(?:소주|맥주|와인|막걸리|술|음료수?|탄산\s*음료|생수|종이\s*컵|일회용)')


def current_request(match,text,now):
    parsed=match['parse']({'text':text},{},{},now)
    if text.count('주말')==1 and WEEKEND_FOR_OTHER_E.search(text) and not HARD_LIFE.search(text):
        return {**parsed,'need_hours':None,'deadline':None}
    if USE_TIME.search(text) and not HARD_LIFE.search(text):
        return {**parsed,'need_hours':None,'deadline':None}
    return parsed


def market_cap(row,raw,now):
    if not isinstance(raw,dict) or not isinstance(raw.get('pairs'),dict):
        return None
    updated=raw.get('ts')
    if type(updated) not in (int,float) or not now-1200<=updated<=now+2:
        return None
    history=raw['pairs'].get(row['sku']+':'+row['grade']) or []
    amounts=[]
    for hours in (6,24):
        amounts=[x[1] for x in history if isinstance(x,list) and len(x)==2
                 and type(x[0]) in (int,float) and now-hours*3600<=x[0]<=now
                 and type(x[1]) is int and x[1]>0]
        if len(amounts)>=3:
            return math.floor(median(amounts)*115/100)
    return None


def recovery_price(row,quote,fees,stock_prices,now,request):
    if row.get('kind')!='food' or row.get('grade') not in ('A','B'):
        return None
    cap=market_cap(row,stock_prices,now)
    bps,flat=fees.get('market_fee_bps'),fees.get('network_fee_credits')
    if cap is None or type(bps) is not int or not 0<=bps<10000 or type(flat) is not int or flat<0:
        return None
    cost=row.get('cost')
    if type(cost) is not int or cost<=0:
        return None
    full=quote.get('cost_with_supply_gas')
    if type(full) is not int or full<cost:
        full=cost+205
    divisor=10000-bps
    floor=((full+flat)*10000+divisor-1)//divisor
    bounds=[cap]
    for ceiling in (row.get('list_price'),request.get('budget')):
        if type(ceiling) is int and ceiling>0:
            bounds.append(ceiling)
    ceiling=min(bounds)
    if not 0<floor<=ceiling:
        return None
    return {'price':floor,'floor':floor,'economic_floor':floor,'ceiling':ceiling,
            'reference':'night_at_cost_verified_market','note':'','ladder':[]}


def clean_customer_lines(lines):
    return [re.sub(r'\s*·\s*현재 판매가 조건 미충족','',line) for line in lines]


def recover_eligible(first,kit,task,request,stock,root,now,fetch,policy,quote,bargain,fulfill,raw_quote=None):
    if now>=NIGHT_END or preview_only(str(request.get('text') or '')):
        return first
    normal=first.get('data') or {}
    existing=normal.get('checkout_jwts') or []
    issued={v['sku'] for v in existing if isinstance(v,dict) and isinstance(v.get('sku'),str)}
    missing={v.get('sku') for v in normal.get('inventory_checks',[])
             if isinstance(v,dict) and v.get('reason')=='conditions'}
    groups=[g for g in (request.get('scope') or {}).get('groups',[])
            if g and not issued.intersection(g) and (g[0] in missing or set(g).intersection(missing))]
    if not groups:
        return first
    market=fulfill['read'](root/'competitor-prices.json',{})
    chosen={sku for group in groups for sku in group}
    available=[u for u in stock if u['sku'] in chosen and u['grade'] in ('A','B')]
    if not available:
        return first
    available_skus={u['sku'] for u in available}
    groups=[[sku for sku in group if sku in available_skus] for group in groups]
    groups=[group for group in groups if group]
    revised={**request,'scope':{'groups':groups}}
    budget=revised.get('budget')
    if type(budget) is int:
        revised['budget']=budget-sum(row.get('price',0) for row in first.get('rows',[]) if isinstance(row,dict))
        if revised['budget']<=0:return first
    baseline=policy['final_price']
    raw_quote=raw_quote or quote
    def final(row,req,book,fees,q,b,prev,sold):
        ordinary=baseline(row,req,book,fees,q,b,prev,sold)
        if ordinary:
            return ordinary
        try:
            price=raw_quote(row,book,fees,prev,False)
            return recovery_price(row,price,fees,market,now,req)
        except (ValueError,KeyError,TypeError):
            return None
    second=fulfill['issue'](kit,task,revised,available,{},None,now,root,fetch,
                           {**policy,'final_price':final},quote,bargain)
    more=second.get('data') or {}
    delivered=more.get('checkout_jwts') or []
    if not delivered:
        return first
    restored={row['sku'] for row in delivered}
    lines=[line for line in first.get('lines',[])
           if not any(line.startswith(sku+':') or '('+sku+')' in line for sku in restored)]
    checks=[row for row in normal.get('inventory_checks',[]) if row.get('sku') not in restored]
    data={**more,**normal,'checkout_jwts':[*existing,*delivered],
          'priced_skus':list(dict.fromkeys([*(normal.get('priced_skus') or []),*(more.get('priced_skus') or [])])),
          'inventory_checks':[*checks,*(more.get('inventory_checks') or [])]}
    return {**first,'lines':[*lines,*(second.get('lines') or [])],
            'rows':[*first.get('rows',[]),*second.get('rows',[])],'data':data}



def run(args,kit):
    return {'mode':'current inquiry constraints and guarded cost floor'}
