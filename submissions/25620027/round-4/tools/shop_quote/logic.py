import hashlib,json,re,runpy,time
from collections import Counter
from functools import lru_cache
from pathlib import Path

DIGEST='7f6e381bd0e34259a679f7d165d5a0e44c825ec8359f03d6003a4d5c1caec970'
PATH=Path('state/owner-prices.json')
SKU=re.compile(r'G[\da-f]{8}',re.I)
PRIMARY={'gab7c8b3d','g02f9f99c','g159be1f8','g0746760c','g5c96ee78','g0d8316fb','g045659e8','g82c2dc86'}


def owner_rows():
    try:
        rows=json.loads(PATH.read_bytes())
        if isinstance(rows,dict):rows=[rows]
        if isinstance(rows,list):return rows
    except (OSError,ValueError):
        pass
    try:
        rows=json.loads(PATH.with_name('owner-prices-last-good.json').read_bytes())['rows']
        if isinstance(rows,list):return rows
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return None


def owner_limit(unit,normal,rows):
    sku=str(unit.get('sku','')).casefold()
    grade=unit.get('grade')
    if sku not in PRIMARY or grade not in ('A','B'):
        return normal
    if rows is None:
        rows=[]
    caps=[r['price'] for r in rows if isinstance(r,dict) and str(r.get('sku','')).casefold()==sku
          and r.get('grade')==grade and type(r.get('price')) is int and r['price']>0]
    established=normal.get('owner_requested')
    if type(established) is int and established>0:
        caps.append(established)
    if not caps:return normal
    bounds=[*caps]
    for ceiling in (normal.get('grade_ceiling'),unit.get('list_price')):
        if type(ceiling) is int and ceiling>0:bounds.append(ceiling)
    ceiling=min(bounds)
    floor=normal['floor']
    eligible=normal.get('grade_eligible',True) and floor<=ceiling
    return {**normal,'price':min(normal['price'],ceiling),'grade_ceiling':ceiling,
            'grade_eligible':eligible,'owner_requested':min(caps),'owner_ceiling':ceiling}

def previous():
    p=Path('tools/.deprecated/shop_quote@8/logic.py')
    if hashlib.sha256(p.read_bytes()).hexdigest()!=DIGEST:raise ValueError('unapproved pricing predecessor')
    return runpy.run_path(str(p))

def approved(unit,rows):
    sku,grade,ceiling=unit.get('sku'),unit.get('grade'),unit.get('list_price')
    if (not isinstance(rows,list) or grade not in ('A','B','C') or not SKU.fullmatch(str(sku))
            or type(ceiling) is not int or ceiling<=0 or unit.get('status','stock')!='stock'):
        return None
    matches=[x for x in rows if isinstance(x,dict) and isinstance(x.get('sku'),str)
             and x['sku'].casefold()==sku.casefold() and x.get('grade')==grade]
    if len(matches)!=1:return None
    row=matches[0];p=row.get('price')
    return p if row.get('approved_below_cost') is True and type(p) is int and 0<p<=ceiling else None

def validated(unit,normal,rows):
    value=approved(unit,rows)
    if value is None:return owner_limit(unit,normal,rows)
    return {**normal,'price':value,'floor':value,'ladder':value,'grade_floor':value,
            'grade_ceiling':value,'grade_eligible':True,'approved_below_cost':True,
            'reference':'owner_approved_below_cost','owner_requested':value}

FLAG=Path('state/owner-price-as-cap.json')
STATE=FLAG.parent


@lru_cache(maxsize=4)
def cached(path,mtime):
    return json.loads(path.read_bytes())


def load(name):
    path=STATE/name
    try:return cached(path,path.stat().st_mtime_ns)
    except (OSError,ValueError):return {}


@lru_cache(maxsize=4)
def market_counts(cache_key,now,aliases):
    data=cached(STATE/'price-ledger-window.json',cache_key)
    rows=data.get('rows') or []
    if not rows or not 0<=now-data['updated_at']<=1200 or min(r[1] for r in rows)>now-21600:
        return None
    owned=Counter()
    total=Counter()
    for _,at,sku,_,_,shop in rows:
        if now-21600<=at<=now:
            sku=sku.casefold()
            total[sku]+=1
            if shop.casefold().rstrip('/') in aliases:owned[sku]+=1
    return owned,total


def sale_share(now,market):
    try:
        path=STATE/'price-ledger-window.json'
        aliases=frozenset(s.casefold().rstrip('/') for s in market['own_aliases'] if isinstance(s,str))
        if not aliases or not 0<=now-market['ts']<=1200:return None
        return market_counts(path.stat().st_mtime_ns,now,aliases)
    except (OSError,ValueError,TypeError,KeyError):return None


def follow_price(unit,raw,owner,auto,share):
    limit=min(owner,unit['list_price'])
    floor=raw['floor']
    protected=share is None or share[1]>0 and 100*share[0]>=15*share[1]
    if floor>limit:
        return {**raw,'price':10**15,'floor':floor,'grade_floor':floor,
                'grade_ceiling':limit,'grade_eligible':False,'owner_requested':owner,
                'owner_ceiling':limit,'reference':'owner_cap_below_floor'}
    value=min(limit,max(floor,owner if protected else auto))
    reason=('share_unverified' if share is None else 'owner_share_protected' if protected else
            'owner_cap_follow_floor' if auto<floor else 'owner_cap_follow')
    return {**raw,'price':value,'ladder':value,'floor':floor,'grade_floor':floor,'grade_ceiling':limit,
            'grade_eligible':True,'owner_requested':owner,'owner_ceiling':limit,'reference':reason}


def price(unit,book,parsed,previous_offer,agent=False):
    engine=previous()
    ordinary=engine['price'](unit,book,parsed,previous_offer,agent)
    rows=owner_rows()
    result=validated(unit,ordinary,rows)
    sku,grade,retail=unit.get('sku'),unit.get('grade'),unit.get('list_price')
    if (not strategy_on(FLAG.parent,'price_follow_107',FLAG.name) or result.get('approved_below_cost') or ordinary.get('reference')=='food_clearance'
            or grade not in ('A','B','C') or not isinstance(sku,str) or type(retail) is not int or retail<=0
            or not isinstance(rows,list)):
        return result
    caps=[r['price'] for r in rows if isinstance(r,dict) and str(r.get('sku','')).casefold()==sku.casefold()
          and r.get('grade')==grade and type(r.get('price')) is int and r['price']>0]
    if not caps:return result
    old=engine['previous']()
    raw_pricer=old['predecessor']()['base']()['price']
    share_gas=ordinary.get('supply_gas_credits',0)
    gas_source=ordinary.get('supply_gas_source')
    raw=engine['add_gas'](unit,book,parsed,previous_offer,agent,raw_pricer,share_gas,gas_source)
    if type(raw.get('floor')) is not int or raw['floor']<=0:return result
    now=int(old['stamp'](parsed.get('now')) or time.time())
    competitors=load('competitor-prices.json')
    counts=sale_share(now,competitors)
    share=None if counts is None else (counts[0][sku.casefold()],counts[1][sku.casefold()])
    auto,_,_=old['target'](unit,{},competitors,load('prices.json'),now)
    answer=follow_price(unit,raw,min(caps),auto,share)
    answer['auto_market_target']=auto
    try:
        with (STATE/'price-decisions.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'at':now,'sku':sku,'grade':grade,'owner':min(caps),'auto':auto,
                 'final':answer['price'] if answer['grade_eligible'] else None,'reason':answer['reference']})+'\n')
    except OSError:pass
    return answer

def band(*args):return price(*args)
def clearance(*args):return previous()['clearance'](*args)
def stamp(*args):return previous()['stamp'](*args)
def food(*args):return previous()['food'](*args)
def eligible(*args):return previous()['eligible'](*args)
def market_fees(*args):return previous()['market_fees'](*args)
def choose(*args):return previous()['choose'](*args)
def run(args,kit):
    if args.get('op')=='price':
        return price(args['unit'],args.get('book',{}),args.get('parsed',{}),args.get('previous'),args.get('agent_trade') is True)
    return previous()['run'](args,kit)


def strategy_on(root, flag, marker):
    if not (root/'strategy-flags.json').is_file():
        return (root/marker).is_file()
    import runpy
    try:
        return runpy.run_path('tools/strategy_flags/logic.py')['enabled'](root,flag,marker)
    except (OSError, ValueError, TypeError, KeyError):
        return (root/marker).is_file()
