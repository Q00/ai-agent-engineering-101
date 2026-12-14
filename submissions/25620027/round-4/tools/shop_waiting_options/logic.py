import json
import re
import httpx
from datetime import datetime, timedelta, timezone

CUSTOMER = re.compile(r'[가-힣A-Za-z]{1,24}-[0-9a-f]{4}', re.I)
PACK = re.compile(r'\d+(?:\.\d+)?\s*(?:kg|ml|g|l|구|알|팩|포|병|개|입|롤|봉)\b', re.I)
STRICT = re.compile(r'[ABC]\s*등급[^.!?\n]{0,7}(?:만|필수|아니면)', re.I)
KST = timezone(timedelta(hours=9))


def read(path, default):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return default


def card_for(root, customer):
    if not isinstance(customer, str) or not CUSTOMER.fullmatch(customer):
        return {}
    path = root / 'customer-cards' / (customer + '.json')
    try:
        if path.stat().st_size > 262144:
            return {}
        card = read(path, {})
        return card if isinstance(card, dict) and card.get('id') == customer else {}
    except OSError:
        return {}


def product(row):
    name = PACK.sub('', str(row.get('name') or ''))
    return row.get('category'), re.sub(r'[^\w가-힣]', '', name).casefold()


def permitted(unit, avoid, matcher, now):
    if unit.get('grade') == 'C' and 'C등급' in avoid:
        return False
    if '임박' in avoid and unit.get('kind') == 'food':
        expiry = unit.get('expires_at')
        if type(expiry) not in (int, float) or expiry < now + 43200:
            return False
    if '큰포장' in avoid:
        small = matcher.get('small_pack')
        leaf = str(unit.get('category') or '').split('>')[-1].strip()
        if not small or not small(unit, leaf):
            return False
    return True


def available_choices(units, reserved, holds, card, request, policy, matcher, now, price, sale_life):
    avoid = (card.get('comment') or {}).get('avoid') or []
    if isinstance(avoid, str):
        avoid = [avoid]
    if card.get('never_c'):
        avoid = [*avoid, 'C등급']
    text = request.get('text') or ''
    requirements = request if STRICT.search(text) else {k:v for k,v in request.items() if k != 'grade'}
    limits = request.get('budget')
    keys = {product(u) for u in units if u['sku'] in reserved and product(u)[1]}
    wanted_grades = {u['grade'] for u in units if u['sku'] in reserved and holds.get(u['unit'],{}).get('until',0)>now}
    last = (card.get('comment') or {}).get('next_reco') or []
    first = card.get('top3_skus') or []
    suggestions = list(dict.fromkeys(x for x in [*first,*last] if isinstance(x,str)))
    fish_category=lambda u: '신선생선' in str(u.get('category') or '') and u.get('kind')=='food'
    fish_wait=any(fish_category(u) for u in units if u['sku'] in reserved)
    matches, favorites = [], []
    for u in units:
        if fish_wait and not fish_category(u):
            continue
        sku = u['sku']
        same = (sku in reserved and u['grade'] not in wanted_grades or sku not in reserved and product(u) in keys)
        favorite = sku in suggestions and sku not in reserved and u['grade'] in ('A','B')
        if not (same or favorite):
            continue
        if holds.get(u['unit'],{}).get('until',0)>now or not permitted(u,avoid,matcher,now):
            continue
        if not sale_life(u,text,now) or not policy['allowed'](u,requirements,now):
            continue
        q = price(u,requirements)
        amount = q.get('price') if isinstance(q,dict) else None
        if type(amount) is not int or amount<=0 or type(limits) is int and amount>limits:
            continue
        option = (u, amount)
        if same:
            matches.append(option)
        if favorite:
            favorites.append(option)
    other=min(matches,key=lambda v:(v[0]['grade']=='C',v[1],v[0]['sku']),default=None)
    pick=min((v for v in favorites if not other or v[0]['sku']!=other[0]['sku']),
             key=lambda v:(suggestions.index(v[0]['sku']),v[1]),default=None)
    return other,pick


def line(label, option, now):
    unit,amount=option
    life = f" · 남은 기한 {max(0,int((unit['expires_at']-now)//3600))}시간" if unit.get('kind')=='food' else ''
    name = str(unit.get('name') or '').strip().replace('\n',' ')[:55]
    return f"{label} {name} · {unit['grade']}등급 · {amount:,}원{life}"


def enrich(waiting,root,args,request,units,policy,matcher,fetch,quote,bargain,now,sale_life):
    if not waiting or not isinstance(waiting.get('reply'),str):
        return waiting
    reply=waiting['reply']
    request={**request,'text':str(args.get('text') or request.get('text') or '')}
    reserved={r.get('sku') for r in (waiting.get('data') or {}).get('inventory_checks',[]) if r.get('reason')=='reserved'}
    if not reserved:
        return waiting
    added=[]
    try:
        window=fetch('/api/restock')
        next_at=window.get('next_opens_at') if window.get('open') else window.get('opens_at')
        if type(next_at) in (int,float) and next_at>now:
            stamp=datetime.fromtimestamp(next_at,KST).strftime('%H:%M')
            added.append(f"다음 공급 창 {stamp} (한국시간)")
    except (httpx.HTTPError,AttributeError,OSError,ValueError,TypeError,KeyError):
        pass
    if not added:
        added.append('다음 공급 창 시각은 아직 확인되지 않았습니다.')
    try:
        chain=fetch('/api/chain')
        fees={'now':now,'market_fee_bps':int(chain['market_fee_bps']),
              'network_fee_credits':(int(chain['network_fee_credits'])+1)//2}
        book=read(root/'prices.json',{})
        sold=set(read(root/'market-sold-skus.json',{}).get('skus',[]))
        card=card_for(root,args.get('claimed_from'))
        holds=read(root/'checkout-reservations.json',{})
        def price(unit,req):
            return policy['final_price'](unit,req,book,fees,quote,bargain,None,sold)
        other,personal=available_choices(units,reserved,holds,card,request,policy,matcher,now,price,sale_life)
        if other:
            added.insert(0,line('지금 결제 가능한 같은 품목',other,now))
        if personal:
            added.append(line('지금 결제 가능한 추천 품목',personal,now))
    except (httpx.HTTPError,AttributeError,OSError,ValueError,TypeError,KeyError):
        pass
    return {**waiting,'reply':'\n'.join([reply,*added])}


def run(args,kit):
    return {'mode':'availability information without issuing or reserving an additional checkout'}
