import json,re,runpy
from datetime import datetime,timedelta,timezone

LIMIT=30000
CUSTOMER=re.compile(r'[가-힣A-Za-z]{1,24}-[0-9a-f]{4}',re.I)
OPT_OUT=re.compile(r'(?<![A-Za-z])C\s*등급.{0,22}(?:제외|말고|안\s*사|싫|사지\s*않|필요\s*없)|임박.{0,22}(?:제외|말고|안\s*사|싫|필요\s*없)|[AB]\s*등급\s*만|[AB]\s*등급\s*이상',re.I)
ACCEPT=re.compile(r'^\s*(?:네[,.\s]+)?(?:그걸로|그\s*(?:상품|할인)으로|(?:임박\s*)?할인\s*상품으로)\s*(?:할게요|주세요|하겠습니다|결제할게요|부탁합니다|결제서\s*(?:주세요|부탁합니다))?\s*[.!]?\s*$')
STOP=re.compile(r'환불|반품|미수령|서명.{0,9}(?:거절|실패)|결제.{0,6}(?:취소|실패)|사지\s*않|안\s*살게|주문\s*취소')
ALREADY=re.compile(r'^\s*임박\s*할인\s*[:·]',re.M)

def read(p,default):
    try:return json.loads(p.read_bytes())
    except (OSError,ValueError):return default

def current(root,now):
    if read(root/'clearance-56-policy.json',{}).get('enabled') is not True:
        return None,None
    approval=read(root/'disposal-live-prices.json',{})
    if (approval.get('approval')!='owner_45_auto' or not 0<=now-approval.get('at',0)<=180
            or not approval.get('offers')):
        return None,None
    summary=read(root/'disposal-live-summary.json',{})
    day=datetime.fromtimestamp(now,timezone(timedelta(hours=9))).date().isoformat()
    reserved=summary.get('max_loss_reserved_credits')
    if (summary.get('status')!='ok' or summary.get('day')!=day
            or approval.get('day_kst')!=day or summary.get('at')!=approval.get('at')
            or type(reserved) is not int or not 0<=reserved<=LIMIT):
        return None,None
    return approval,reserved

def available(root,inventory,now,task=None,price_rule=None):
    doc,reserved=current(root,now)
    if not doc:return []
    if price_rule is None:
        price_rule=runpy.run_path('tools/shop_live_disposal_price/logic.py')['price']
    holds=read(root/'checkout-reservations.json',{})
    valid=[]
    for row in inventory:
        key=row.get('unit')
        life=row.get('expires_at')
        if (not key or row.get('status','stock')!='stock' or not row.get('cert')
                or type(life) not in (int,float) or not 1800<life-now<=43200):
            continue
        hold=holds.get(key,{})
        if hold.get('until',0)>now and (not task or hold.get('task')!=task):continue
        staged=price_rule(row,None,now,doc)
        if not staged or staged.get('reference')!='disposal_auto_45':continue
        value,cost=staged['price'],row['cost']
        if not type(value) is int or not 0<value or 2*value<cost or max(0,cost-value)>reserved:continue
        valid.append({'sku':row['sku'],'unit':key,'row':row,'price':value,
                      'until':min(doc['offers'][key]['offer_until'],life-1800)})
    return sorted(valid,key=lambda offer:(offer['row']['expires_at'],offer['price'],offer['unit']))

def line(deal,now):
    row=deal['row']
    remain=int(max(0,row['expires_at']-now)//60)
    hours,minutes=divmod(remain,60)
    life=(f'{hours}시간 ' if hours else '')+f'{minutes}분'
    label=' '.join(str(row.get('name') or row['sku']).split())[:65]
    return f"임박 할인: {label} {deal['price']:,}원({row['grade']}등급, 남은 {life}, 오늘 드실 분께)"

def previous_purchase(root,customer,sku):
    if not CUSTOMER.fullmatch(customer):return False
    card=read(root/'customer-cards'/f'{customer}.json',{})
    if card.get('id')!=customer:return False
    p=card.get('by_sku',{}).get(sku,{})
    return type(p.get('n')) is int and p['n']>0

def eligible_request(text,profile,card=None):
    return (not STOP.search(text) and not OPT_OUT.search(text)
            and not (profile or {}).get('hide_c') and not (card or {}).get('never_c'))

def matches(text,row,items,scope,matcher):
    if matcher['stock_names'](text,[row]):return True
    return any((item.get('label') in scope['FOOD'] and scope['category_matches'](row,item['label']))
               or matcher['matches'](row,item) for item in items)

def run(args,kit):
    return {'mode':'approved near-expiry discounts with bounded visibility'}
