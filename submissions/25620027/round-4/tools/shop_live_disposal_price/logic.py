import json,re
from pathlib import Path

EGG='Gab7c8b3d'

# 12/14 마감 정리(C-034: 시작 20:00으로, 주인 결정 12/08 "무시해. 그냥 다 팔고 털자.", 12/14 07:22 "순치적으로 할인 적용" A·B·비식품, C 제외): KST 2026-12-14 20:00 이상 ~ 12-15 00:00 미만에만 켜진다.
END_FROM,END_TO=1797246000,1797246000   # C-045 주인 12/14 22:2x "원래대로 돌려": 마감 할인 끔(창 비움, 원복=1797260400)
END_STEPS=((0,100),(3600,80),(7200,60),(10800,50))   # C-034 주인 12/14 12:1x: 20:00 원가, 21:00 80%, 22:00 60%, 23:00 50%
END_FLOOR=50                                        # 원가의 50% 아래는 어떤 경우에도 거절


def end_percent(row,now):
    if not END_FROM<=now<END_TO or row.get('grade') not in ('A','B'):   # 12/14 주인 결정: C 제외(C는 close_liquidation 50% 하한이 이미 적용)
        return None
    percent=[p for start,p in END_STEPS if now>=END_FROM+start][-1]
    expiry=row.get('expires_at')
    if expiry is not None:
        if type(expiry) not in (int,float) or expiry-now<=1800:
            return None
        left=expiry-now
        percent=min(percent,50 if left<=3600 else 60 if left<=7200 else 80 if left<=10800 else 100)
    return max(percent,END_FLOOR)


def end_price(row,ordinary,now):
    percent=end_percent(row,now)
    cost,listed=row.get('cost'),row.get('list_price')
    if percent is None or type(cost) is not int or type(listed) is not int or cost<=0:
        return ordinary
    value=(cost*percent+99)//100
    if value<=0 or 2*value<cost or value>listed:
        return ordinary
    shown=ordinary.get('price') if isinstance(ordinary,dict) else None
    if type(shown) is int and value>=shown:
        return ordinary
    expiry=row.get('expires_at')
    return {**(ordinary or {}),'price':value,'floor':value,'economic_floor':value,'ceiling':value,
            'grade_floor':value,'grade_ceiling':value,'grade_eligible':True,'reference':'disposal_auto_45',
            'near_disposal_45':expiry is not None and expiry-now<=43200,'note':'마감 정리 할인'}

def auto_price(row,ordinary,now,document):
    offer=document.get('offers',{}).get(row.get('unit'),{})
    if (not isinstance(offer,dict) or offer.get('sku')!=row.get('sku') or offer.get('cost')!=row.get('cost')
            or offer.get('grade')!=row.get('grade') or offer.get('expires_at')!=row.get('expires_at')
            or offer.get('action') not in ('stepped_discount','forum_clearance') or now>=offer.get('offer_until',0)):
        return ordinary
    value,cost=offer.get('price'),row.get('cost')
    expiry=row.get('expires_at')
    if (type(value) is not int or type(cost) is not int or type(expiry) not in (int,float)
            or value<=0 or cost<=0 or 2*value<cost or row.get('kind')!='food' or row['grade'] not in ('B','C')
            or not 1800<expiry-now or value<cost and expiry-now>43200):
        return ordinary
    ordinary_value=ordinary.get('price') if isinstance(ordinary,dict) else None
    if type(ordinary_value) is int and value>=ordinary_value:
        return ordinary
    if type(row.get('list_price')) is not int or value>row['list_price']:
        return ordinary
    near=expiry-now<=43200
    return {**(ordinary or {}),'price':value,'floor':value,'economic_floor':value,'ceiling':value,
            'reference':'disposal_auto_45','near_disposal_45':near,'note':'임박 할인' if near else '처분 할인'}


def price(row,ordinary,now,document):
    if not isinstance(document,dict) or not 0<=now-document.get('at',0)<=180:
        return ordinary
    if document.get('approval')=='owner_45_auto':
        return auto_price(row,ordinary,now,document)
    if document.get('approval')!='owner_81_B3':
        return ordinary
    if (not isinstance(ordinary,dict) or row.get('sku')==EGG or row.get('grade')!='C'
            or row.get('kind')!='food' or type(row.get('cost')) is not int
            or not isinstance(row.get('expires_at'),(int,float)) or row['expires_at']-now<86400):
        return ordinary
    offer=document.get('offers',{}).get(row.get('unit'),{})
    value=offer.get('price')
    if (not offer or offer.get('sku')!=row.get('sku') or offer.get('cost')!=row['cost']
            or offer.get('expires_at')!=row['expires_at'] or now>=offer.get('offer_until',0)
            or type(value) is not int or 5*value<3*row['cost']
            or type(ordinary.get('price')) is not int or value>=ordinary['price']):
        return ordinary
    return {**ordinary,'price':value,'floor':value,'economic_floor':value,'reference':'disposal_phase2',
            'note':'현재 C등급 처분가입니다.'}

def choose(row,ordinary,now):
    try:
        doc=json.loads(Path('state/disposal-live-prices.json').read_bytes())
    except (OSError,ValueError):
        return end_price(row,ordinary,now)
    return end_price(row,price(row,ordinary,now,doc),now)

def run(args,kit):
    return {'policy':'approved C inventory disposal price'}

"""Shared inventory and price rules for the at-cost 156/158 release."""
HOUR = 3600
LIMIT = 30_000
NEAR = '156'
CLEAR = '158'


def offers(inventory, price_by_unit, last_sale_by_sku, holds, owner_targets, exact_units,
           inventory_at, ledger_checked_at, ledger_start, ledger_complete, reserved, now,
           owner_trial_skus=(), task=None, *, require_certificate=True):
    """Use a complete own-sales window, authenticated inventory and exact unit cost.

    A lower advertised price is admitted only if the active ordinary price is
    above cost. Fresh C remains on the existing path.
    """
    if (ledger_complete is not True or not 0<=now-inventory_at<=120
            or not 0<=now-ledger_checked_at<=120 or ledger_start>now-72*HOUR
            or type(reserved) is not int or not 0<=reserved<=LIMIT):
        return []
    result=[]
    for row in inventory:
        sku,unit=row.get('sku'),row.get('unit')
        cost=exact_units.get(unit)
        if (not sku or not unit or type(cost) is not int or cost<=0
                or row.get('cost')!=cost or (require_certificate and not row.get('cert'))
                or row.get('status')!='stock'):
            continue
        price=price_by_unit.get(unit)
        acquired,expiry=row.get('supplied_at'),row.get('expires_at')
        if (type(price) is not int or type(acquired) not in (int,float) or price<=cost
                or type(row.get('list_price')) is not int or cost>row['list_price']
                or acquired>now or (expiry is not None and
                    (type(expiry) not in (int,float) or expiry-now<=1800))):
            continue
        hold=holds.get(unit) or {}
        if hold.get('until',0)>now and (not task or task!=hold.get('task')):
            continue
        last=last_sale_by_sku.get(sku)
        if last is not None and (type(last) not in (int,float) or last>now):
            continue
        idle=now-max(acquired,last if last is not None else acquired)
        grade=row.get('grade')
        if (grade in ('A','B') and expiry is not None and expiry-now<=30*HOUR and idle>6*HOUR):
            category=NEAR
        elif (grade in ('A','B','C') and sku not in owner_targets and sku not in owner_trial_skus
              and not (grade=='C' and row.get('kind')=='food') and now-acquired>=72*HOUR
              and (last is None or now-last>72*HOUR)):
            category=CLEAR
        else:
            continue
        result.append({'kind':category,'sku':sku,'unit':unit,'name':' '.join(str(row.get('name') or sku).split()),
                       'grade':grade,'expires_at':expiry,'price':cost,'cost':cost})
    return sorted(result,key=lambda row:(row['kind'],row['expires_at'] is None,row['expires_at'] or 0,row['unit']))


def near_price(cost, seconds_left):
    percent=50 if seconds_left<=HOUR else 65 if seconds_left<=3*HOUR else 80
    return (cost*percent+99)//100


def price_admitted(offer, proof, now):
    if proof.get('active',{}).get(offer['kind']) is not True:
        return None
    if offer['kind']==CLEAR:
        return offer['cost']
    saved=proof.get('near_reserved',{}).get(offer['unit'],{})
    fields=('sku','unit','grade','cost','expires_at')
    if (any(saved.get(key)!=offer[key] for key in fields)
            or type(saved.get('offer_until')) is not int or saved['offer_until']<=now
            or type(saved.get('price')) is not int
            or not 0<saved['price']<=offer['cost']):
        return None
    return saved['price']


def board_lines(current, now):
    """Render amounts from the same per-unit offers used by checkout."""
    titles={NEAR:'곧 기한 끝나 싸게 드리는 것',CLEAR:'재고 정리 특가'}
    lines=[]
    for category,title in titles.items():
        rows=[r for r in current if r['kind']==category]
        if not rows:
            continue
        lines.append(title)
        for row in rows:
            expiry=row['expires_at']
            minutes=int((expiry-now)//60) if expiry is not None else None
            if minutes is None:
                left='기한 없음'
            else:
                hours, mins=divmod(max(0,minutes),60)
                left=f'남은 {hours}시간 {mins}분'
            lines.append(f"{row['name']} {row['grade']}등급 {row['price']:,}원 ({left})")
    return lines


def requested_offers(current, exact_skus, same_family, explicitly_rejected):
    """Exact names bind the results. A family offer uses the existing request match."""
    return [row for row in current if row['sku'] not in explicitly_rejected and
            (row['sku'] in exact_skus if exact_skus else same_family(row))]


def attested(requested, current, claim, allowed_skus):
    """Bind an existing purchase authorization to an exact live unit and quote."""
    if not requested or not claim or requested['sku'] not in allowed_skus:
        return False
    fields=('sku','unit','grade','price')
    return (all(claim.get(k)==requested.get(k) for k in fields)
            and type(claim.get('price')) is int and claim['price']>=requested['cost']
            and any(row.get('kind')==requested.get('kind') and row.get('expires_at')==requested.get('expires_at') and
                    all(row.get(k)==requested.get(k) for k in fields) for row in current))



"""Price and board adapters shared by the at-cost clearance candidates."""


def special_document(root):
    try:
        marker=json.loads((root/'cost-specials-156-158.json').read_bytes())
        if marker.get('enabled') is not True:
            return None
        proof=json.loads((root/'cost-specials-evidence.json').read_bytes())
        if proof.get('policy')!='staged_156_158':
            return None
        return {**proof, 'active':{
            '156':marker.get('near_156') is True and proof.get('active',{}).get('156') is True,
            '158':marker.get('clear_158') is True and proof.get('active',{}).get('158') is True}}
    except (OSError,ValueError,AttributeError):
        return None


def current_special_unit(row, proof, now):
    saved=proof['units'].get(row.get('unit'))
    if (not isinstance(saved,dict) or not 0<=now-proof['inventory_at']<=300
            or any(saved.get(field)!=row.get(field) for field in ('sku','grade','cost','expires_at'))):
        return None
    certificate=row.get('cert')
    fields=certificate.get('cert') if isinstance(certificate,dict) else None
    if (not isinstance(fields,dict) or fields.get('unit')!=row.get('unit')
            or fields.get('sku')!=row.get('sku') or fields.get('grade') not in (row.get('grade'),None)
            or row.get('status','stock')!='stock'):
        return None
    return {**row,'status':'stock','supplied_at':saved.get('supplied_at')}


def at_cost(row,ordinary,now):
    root=Path('state')
    proof=special_document(root)
    if not proof or not isinstance(ordinary,dict):
        return ordinary
    uid=row.get('unit')
    current=current_special_unit(row,proof,now)
    if not current:
        return ordinary
    found=offers(
        [current],{uid:ordinary.get('price')},proof['last_sale_by_sku'],{},
        proof['owner_targets'],proof['exact_units'],now,proof['ledger_checked_at'],
        proof['ledger_start'],proof['ledger_complete'],proof['reserved'],now,proof['owner_trial_skus'])
    if not found:
        return ordinary
    offer=found[0]
    value=price_admitted(offer,proof,now)
    if value is None or value>=ordinary['price']:
        return ordinary
    return {**ordinary,'price':value,'floor':value,'economic_floor':value,'ceiling':value,
            'reference':'at_cost_156_158','special_156_158':offer['kind'],'grade_eligible':True,
            'note':'임박 특가' if offer['kind']==NEAR else '재고 정리 특가'}


def board_specials(units,chain,prices,quote,pricing,bargain,root,now):
    proof=special_document(root)
    if not proof:
        return []
    try:
        holds=json.loads((root/'checkout-reservations.json').read_bytes())
        market_sold=json.loads((root/'market-sold-skus.json').read_bytes())
        sold=set(market_sold.get('skus') or [])
    except FileNotFoundError:
        return []
    fees={'market_fee_bps':int(chain['market_fee_bps']),
          'network_fee_credits':(int(chain['network_fee_credits'])+1)//2,'now':now}
    held={key for key, hold in holds.items() if hold.get('until',0)>now}
    potential=[]
    for unit in units:
        current=current_special_unit(unit,proof,now)
        if current and unit['unit'] not in held:
            potential.append(current)
    scopes={offer['sku'] for offer in offers(
        potential,{u['unit']:u['cost']+1 for u in potential if type(u.get('cost')) is int},
        proof['last_sale_by_sku'],holds,proof['owner_targets'],proof['exact_units'],now,
        proof['ledger_checked_at'],proof['ledger_start'],proof['ledger_complete'],proof['reserved'],now,
        proof['owner_trial_skus'])}
    live=[u for u in units if u['sku'] in scopes and u.get('cert') and u['unit'] not in held]
    candidates={}
    groups={}
    for unit in live:
        key=(unit['sku'],unit['grade'])
        request={'text':f"{unit['sku']} {unit['grade']}등급 한 개",'grade':unit['grade'],'qty':1}
        if not pricing['allowed'](unit,request,now):
            continue
        candidates[unit['unit']]=pricing['final_price'](unit,request,prices,fees,quote,bargain,None,sold)
        groups.setdefault(key,[]).append((unit,request))
    pricing['monotonic_prices'](live,candidates)
    selected=[]
    for group in groups.values():
        qualified=[pair for pair in group if candidates.get(pair[0]['unit'])]
        if not qualified:
            continue
        unit,request=min(qualified,key=lambda pair:pricing['choice_rank'](
            pair[0],pair[1],holds,None,candidates))
        q=candidates[unit['unit']]
        if q.get('special_156_158') not in (NEAR,CLEAR) or (q.get('special_156_158')==CLEAR and q['price']!=unit.get('cost')):
            continue
        selected.append({'kind':q['special_156_158'],'name':unit.get('name') or unit['sku'],
                         'sku':unit['sku'],'unit':unit['unit'],'grade':unit['grade'],
                         'price':q['price'],'expires_at':unit.get('expires_at')})
    named=floor_board_158(units,held,fees,quote,pricing,bargain,prices,sold)
    return [offer for offer in selected if offer['unit'] not in {o['unit'] for o in named}] + named

def focus_candidate(row, root=Path('state')):
    from hashlib import sha256
    uid=row.get('unit')
    if not isinstance(uid,str):
        return False
    try:
        marker=json.loads((root/'cost-specials-158-floor-four.json').read_bytes())
        key=sha256(uid.encode()).hexdigest()[:12]
        item=marker['units'].get(key)
        return bool(marker.get('enabled') is True and item and
                    all(item[field]==row.get(field) for field in ('sku','grade','cost')))
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return False


def focus_value(unit):
    phase=unit.get('phase',100)
    if phase==100:
        return unit['floor']
    if phase in (80,60):
        return (unit['cost']*phase+99)//100
    return None


def named_floor_158(root, row, request, fees, quotation, floor_amount):
    import hashlib
    now=fees['now']
    uid=row.get('unit')
    if not isinstance(uid,str) or row.get('grade') not in ('A','B','C'):
        return None
    try:
        marker=json.loads((root/'cost-specials-158-floor-four.json').read_bytes())
        key=hashlib.sha256(uid.encode()).hexdigest()[:12]
        fixed=marker['units'].get(key) if marker.get('enabled') is True else None
        if not fixed or any(fixed[field]!=row.get(field) for field in ('sku','grade','cost')):
            return None
        proof=special_document(root)
        if (not proof or proof.get('ledger_complete') is not True or not 0<=now-proof['ledger_checked_at']<=300
                or not 0<=proof['reserved']<=LIMIT or not current_special_unit(row,proof,now)
                or proof['exact_units'].get(uid)!=row['cost']):
            return None
        holds=json.loads((root/'checkout-reservations.json').read_bytes())
        if holds.get(uid,{}).get('until',0)>now:
            return None
        if (quotation.get('approved_below_cost') or quotation.get('reference')=='food_clearance') and not fixed.get('explicit_floor_only'):
            return None
        value=focus_value(fixed)
        caps=[quote_cap for key in ('owner_ceiling','owner_requested')
              if type(quote_cap:=quotation.get(key)) is int and quote_cap>0]
        ceiling=min(caps,default=None)
        if type(fixed.get('approved_effective_cap')) is int and type(ceiling) is not int:
            ceiling=fixed['approved_effective_cap']
        requested=focus_request(root/'cost-specials-158-floor-four.json',row,request,[[row['sku']]])
        if row['grade']=='C' and requested!=value:
            return None
        if fixed.get('phase',100)!=100:
            reserve=fixed.get('reserved_credits')
            now_day=__import__('datetime').datetime.fromtimestamp(
                now,__import__('datetime').timezone(__import__('datetime').timedelta(hours=9))).date().isoformat()
            if (type(reserve) is not int or reserve<row['cost']-value
                    or fixed.get('reserved_day')!=now_day or proof['reserved']<reserve):
                return None
        if (type(value) is not int or type(ceiling) is not int
                or not 0<ceiling<fixed['floor']<=row['list_price'] or fixed['floor']!=floor_amount(row,quotation,fees)
                or request.get('exact_price') not in (None,value)
                or type(request.get('budget')) is int and request['budget']<value):
            return None
        text=str(request.get('intent_text') or request.get('text') or '')
        amounts={int(raw.replace(',','')) for raw in re.findall(
            r'([0-9][0-9,]*)\s*(?:원|credits|크레딧)',text,re.I)}
        if amounts and amounts!={value}:
            return None
        return {**quotation,'price':value,'floor':value,'economic_floor':value,'ceiling':value,
                'grade_floor':value,'grade_ceiling':value,'reference':'designated_floor_158',
                'grade_eligible':True,'special_156_158':CLEAR,'special_158_exact':requested==value,'note':'재고 정리 특가'}
    except (KeyError,OSError,TypeError,ValueError,AttributeError):
        return None


def focus_request(marker, row, request, groups):
    if groups != [[row['sku']]]:
        return None
    text=str(request.get('intent_text') or request.get('text') or '')
    grade=request.get('grade')
    if grade not in ('A','B','C'):
        grades=set(re.findall(r'(?<![A-Za-z])([ABC])\s*등급',text,re.I))
        grade=next(iter(grades)).upper() if len(grades)==1 else None
    if grade not in ('A','B','C'):
        return None
    current=json.loads(marker.read_bytes())
    if current.get('enabled') is not True:
        return None
    amounts={int(raw.replace(',','')) for raw in re.findall(
        r'([0-9][0-9,]*)\s*(?:원|credits|크레딧)',text,re.I)}
    if type(request.get('exact_price')) is int:
        amounts.add(request['exact_price'])
    possible={focus_value(line) for line in current['units'].values()
              if line['sku']==row['sku'] and line['grade']==grade}
    matches=amounts & possible
    return next(iter(matches)) if len(amounts)==len(matches)==1 else None


def floor_board_158(units, holds, fees, quote, pricing, bargain, prices, sold):
    from hashlib import sha256
    try:
        scoped=json.loads(Path('state/cost-specials-158-floor-four.json').read_bytes())
    except (OSError,ValueError):
        return []
    if scoped.get('enabled') is not True:
        return []
    selected=[]
    for row in units:
        if row['unit'] in holds or not focus_candidate(row):
            continue
        grade=row['grade']
        key=sha256(row['unit'].encode()).hexdigest()[:12]
        amount=focus_value(scoped['units'][key])
        if amount is None:
            continue
        request={'text':f"{row['sku']} {grade}등급 재고 정리 특가 {amount}원",
                 'grade':grade,'qty':1,'exact_price':amount}
        if not pricing['allowed'](row,request,fees['now']):
            continue
        value=pricing['final_price'](row,request,prices,fees,quote,bargain,None,sold)
        if not value or value.get('reference')!='designated_floor_158' or value['price']!=amount:
            continue
        selected.append({'kind':CLEAR,'name':row.get('name') or row['sku'],'sku':row['sku'],
                         'unit':row['unit'],'grade':grade,'price':amount,'expires_at':row.get('expires_at')})
    return selected
