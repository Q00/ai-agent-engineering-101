from pathlib import Path
import json
import re,runpy
from functools import lru_cache
from datetime import datetime,timedelta,timezone

SKU=re.compile(r'(?<![a-zA-Z0-9_])G[0-9a-f]{8}(?![a-zA-Z0-9_])',re.I)
ACK=re.compile(r'(?:은|는)?\s*(?:알겠습니다|됐습니다|괜찮습니다|이제\s*필요\s*없|필요\s*없|말고|제외)')
NO_C=re.compile(r'(?<![A-Za-z])C(?:\s*등급)?.{0,12}(?:안\s*(?:사|산|삽|삼|받)|사지\s*않|빼|제외|말고|필요\s*없|보류|아닌)|'
              r'(?:제외|말고|빼고).{0,9}(?<![A-Za-z])C\s*등급',re.I)
STRICT=re.compile(r'확인서(?:의|에|에는|\s*안에)?[^.!?\n]{0,30}(?:grade|등급)[^.!?\n]{0,18}(?:명시|표시|기재)',re.I)
MIN_B=re.compile(r'B\s*등급\s*이상',re.I)

def hours(seconds):
    left=max(0,int(seconds))
    return f'{left//86400}일 {left//3600%24}시간' if left>=86400 else f'{left//3600}시간 {left//60%60}분'

def group_list(request,units):
    text=str(request.get('text') or '')
    ids={m[0].casefold() for m in SKU.finditer(text) if not ACK.match(text[m.end():])}
    scoped=request.get('scope') or {}
    groups=scoped.get('groups',request.get('groups',[])) or []
    if isinstance(groups,str):groups=[groups]
    groups=[[g] if isinstance(g,str) else list(g) for g in groups]
    if request.get('trusted_groups') and groups:return groups
    if ids:
        return [[sku] for sku in dict.fromkeys(u['sku'] for u in units) if sku.casefold() in ids]
    if groups:return groups
    sticky=request.get('sticky') or {}
    return [[sticky['sku']]] if sticky.get('sku') else []

@lru_cache(maxsize=1)
def egg_policy():
    return runpy.run_path('tools/shop_egg_policy/logic.py')

def allowed(row,request,now):
    text=str(request.get('text') or '')
    grade=row['grade']
    if grade=='C' and row.get('sku')=='Gab7c8b3d':
        if not egg_policy()['may_issue'](row,text,request.get('history'),now):return False
    if grade=='C' and NO_C.search(text):return False
    if request.get('grade') in ('A','B','C') and grade!=request['grade'] and not (MIN_B.search(text) and grade=='A'):
        return False
    if MIN_B.search(text) and grade=='C':return False
    due=request.get('deadline')
    if type(due) not in (float,int) and type(request.get('need_hours')) in (float,int):
        due=now+3600*request['need_hours']
    left=row.get('expires_at')
    if row.get('kind')=='food':
        return type(left) in (int,float) and left>now+1800 and (type(due) not in (int,float) or left>=due)
    return not left or left>now

ADDONS={'Gab7c8b3d':'계란 20구','G02f9f99c':'총각김치','G5c96ee78':'실큰두부','Gdd41552f':'콩나물'}
SOON=re.compile(r'오늘|내일|바로|즉시|곧')
USE=re.compile(r'먹|쓸|사용|요리|조리|해\s*먹')
PREFERRED=re.compile(r'(?<![A-Za-z])(?:[AB]\s*[·ㆍ/·]|[AB])\s*등급',re.I)

def immediate(request):
    text=str(request.get('text') or '')
    return bool(SOON.search(text) and USE.search(text) and not NO_C.search(text)
                and not PREFERRED.search(text) and request.get('grade') not in ('A','B'))

def floor_amount(row,q,fees):
    cost=q.get('cost_with_supply_gas')
    if type(cost) is not int or cost<row['cost']:
        gas=q.get('supply_gas_credits')
        cost=row['cost']+(gas if type(gas) is int and gas>0 else 205)
    percentage=104 if row.get('kind')!='food' and row['grade']=='B' else 102
    total=(cost*percentage+99)//100+fees['network_fee_credits']
    den=10000-fees['market_fee_bps']
    return (total*10000+den-1)//den

def tier_target(row,now):
    left=row['expires_at']-now
    percent=45 if left>86400 else 38 if left>43200 else 30 if left>21600 else None
    return (row['list_price']*percent+50)//100 if percent else None

def monotonic_prices(units,priced):
    groups={}
    for u in units:
        if priced.get(u['unit']) and not priced[u['unit']].get('special_158_exact'):
            groups.setdefault(u['sku'],{}).setdefault(u['grade'],[]).append(u['unit'])
    for grade_rows in groups.values():
        bound=None
        for grade in ('A','B','C'):
            values=[]
            for unit in grade_rows.get(grade,[]):
                p=priced[unit]
                ceil=min(p['ceiling'],bound) if bound is not None else p['ceiling']
                low=p.get('economic_floor',p['floor']) if ceil<p['floor'] else p['floor']
                if ceil<low:
                    priced[unit]=None
                    continue
                value=min(ceil,p['price'])
                priced[unit]={**p,'price':value,'floor':low,'ceiling':ceil,'note':p.get('note','') if value==p['price'] else ''}
                values.append(value)
            if values:bound=min(values)
    return priced

def choice_rank(u,request,holds,task,prices):
    expiry=u.get('expires_at') or float('inf')
    quality=str(request.get('taste') or request.get('preference'))=='quality'
    grade=u['grade']
    rank=(grade!='C') if immediate(request) and u.get('sku')!='Gab7c8b3d' else (grade=='C')
    return rank,grade if quality else '',holds.get(u['unit'],{}).get('task')!=task,prices[u['unit']]['price'],expiry,u['unit']

def addons(stock,selected,book,fees,quote,bargain,sold,request):
    if not set(ADDONS)&selected:return ''
    suggested=[]
    for sku,label in ADDONS.items():
        if sku in selected or sku not in sold:continue
        available=[p['price'] for u in stock if u['sku']==sku and u['grade'] in ('A','B') and allowed(u,{},fees['now'])
                   and (p:=final_price(u,{},book,fees,quote,bargain,None,sold))
                   and p.get('reference') not in ('food_clearance','owner_approved_below_cost')]
        if available:suggested.append(f'{label} {min(available):,}원')
        if len(suggested)==2:break
    return ('함께 쓰기 좋은 품목: '+', '.join(suggested)+' · 원하시는 품목을 한 번에 말씀해 주세요.') if suggested else ''

def market_trial_price(row,q,fees):
    if (not q or q.get('approved_below_cost') or q.get('reference')=='food_clearance'
            or q.get('owner_requested') or not row.get('unit')):
        return q
    try:
        trials=json.loads(Path('state/demand-trials.json').read_bytes())
    except (OSError,ValueError,TypeError):
        return q
    now=fees.get('now',0)
    trial=next((r for r in trials.values() if r.get('status')=='active' and r.get('signal')=='market_scan'
                and now<r.get('bought_at',0)+21600 and r.get('sku')==row.get('sku')
                and row['unit'] in r.get('units',{})),None)
    if not trial or type(trial.get('sale_median')) is not int:return q
    low=q.get('grade_floor',q.get('floor'))
    high=q.get('grade_ceiling',row.get('list_price'))
    if type(low) is not int or type(high) is not int:return q
    low=max(low,floor_amount(row,q,fees))
    high=min(high,row['list_price'])
    if low>high:return q
    amount=max(low,min(high,trial['sale_median']))
    return {**q,'price':amount,'floor':low,'grade_floor':low,'ladder':amount,
            'grade_eligible':True,'reference':'market_trial_median','note':''}

@lru_cache(maxsize=1)
def ordinary_helper():
    return runpy.run_path('tools/shop_ordinary_price/logic.py')

def baseline_final_price(row,request,book,fees,quote,bargain,previous,sold):
    ordinary_tool=ordinary_helper()
    ordinary=ordinary_tool['ordinary_price'](row,request,book,fees,quote,bargain,previous,sold,
        market_trial_price,floor_amount,tier_target)
    focus_marker=Path('state/cost-specials-158-floor-four.json')
    if focus_marker.is_file():
        try:
            focus=runpy.run_path('tools/shop_live_disposal_price/logic.py')
            groups=group_list(request,[row])
            matched=any(row['sku'] in group for group in groups)
            selected=focus['focus_request'](focus_marker,row,request,groups) if matched else None
            named=None
            if (row.get('grade') in ('A','B','C') and allowed(row,request,fees['now'])
                    and (not request.get('text') or matched) and focus['focus_candidate'](row)):
                q=quote({**row,'food':row.get('kind')=='food'},book,fees,None,True)
                named=focus['named_floor_158'](focus_marker.parent,row,request,fees,q,floor_amount)
            if selected is not None:
                return named if named and named['price']==selected else None
            if named:
                return named
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            pass
    scope=ordinary_tool.get('p1_172_unit')
    if (scope and scope(row,fees['now'])[0]!='ordinary'
            and not (1797246000<=fees['now']<1797260400 and row.get('grade') in ('A','B'))):   # 12/14 마감 정리: A·B는 P1 172 단위도 단계가
        return ordinary
    legacy_active=(row.get('grade') in ('B','C') and Path('state/disposal-live-prices.json').is_file()
                   or 1797246000<=fees['now']<1797260400)   # 12/14 20:00~24:00 KST 마감 정리(C-034): 등급·표식 파일과 무관
    special_active=Path('state/cost-specials-156-158.json').is_file()
    if not (legacy_active or special_active):
        return ordinary
    try:
        pricing=runpy.run_path('tools/shop_live_disposal_price/logic.py')
        legacy=pricing['choose'](row,ordinary,fees['now']) if legacy_active else ordinary
        if special_active and any(row['sku'] in group for group in group_list(request,[row])):
            special=pricing['at_cost'](row,ordinary,fees['now'])
            if special is not ordinary and (legacy is ordinary or special['price']<=legacy['price']):
                return special
        return legacy
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        pass
    return ordinary



# Scheduled liquidation: pinned within this existing 117 file.
PRIMARY=frozenset(('G08f8a849','Gab7c8b3d','G02f9f99c','G045659e8','G82c2dc86','G5c96ee78','G159be1f8'))
END=1797260340

def active(flag,now):
    return isinstance(flag,dict) and flag.get('enabled') is True and flag.get('end_at')==END and type(now) is int and now<END

def l4_stop(root,now):
    """New supply is closed from L4 until the enabled marker is switched off."""
    try:flag=json.loads((root/'close-liquidation.json').read_bytes())
    except FileNotFoundError:return False
    except (OSError,ValueError,TypeError):return True
    if not isinstance(flag,dict):return True
    if flag.get('enabled') is not True:return False
    return flag.get('end_at')!=END or type(now) not in (int,float) or now>=END-3*3600

def l4_guarded_coin(root,coin):
    """Keep 402 receipt time in memory and bind it to the exact wallet transfer."""
    import hashlib,httpx
    try:flag=json.loads((root/'close-liquidation.json').read_bytes())
    except FileNotFoundError:return coin
    except (OSError,ValueError,TypeError):flag=None
    if isinstance(flag,dict) and flag.get('enabled') is not True:return coin
    original=coin['supply']
    def supply(post,get,kit,scope,order,cap,clock,pause,*extra,**kwargs):
        try:pending=json.loads((scope/'supply-payment.json').read_bytes())
        except FileNotFoundError:pending=None
        except (OSError,ValueError,TypeError):return httpx.Response(422,json={'error':'close_pending_unreadable'})
        paid=isinstance(pending,dict) and isinstance(pending.get('tx_hash'),str) and bool(pending['tx_hash'])
        if l4_stop(root,clock()) and not paid:
            return httpx.Response(422,json={'error':'close_liquidation_new_supply_stopped'})
        accepted={}
        def guarded_post(body):
            if 'sku' not in body:return post(body) # Existing paid transaction confirmation.
            if l4_stop(root,clock()):return httpx.Response(422,json={'error':'close_liquidation_new_supply_stopped'})
            response=post(body)
            stamp=clock()
            if response.status_code==402:
                if l4_stop(root,stamp):return httpx.Response(422,json={'error':'close_liquidation_new_supply_stopped'})
                try:token=response.json().get('quote')
                except (ValueError,AttributeError):token=None
                if isinstance(token,str) and token:
                    accepted.update(token=token,at=stamp,sku=body.get('sku'))
            return response
        class GuardedKit:
            def __getattr__(self,name):return getattr(kit,name)
            def pay(self,to,wei,data,role):
                if l4_stop(root,clock()):
                    token=accepted.get('token')
                    if (not isinstance(token,str) or accepted.get('sku')!=order.get('sku')
                            or type(accepted.get('at')) not in (int,float) or accepted['at']>=END-3*3600
                            or data!='0x'+hashlib.sha256(token.encode()).hexdigest()):
                        raise ValueError('close_liquidation_unverified_prior_quote')
                return kit.pay(to,wei,data,role=role)
        return original(guarded_post,get,GuardedKit(),scope,order,cap,clock,pause,*extra,**kwargs)
    return {**coin,'supply':supply}

def target(flag,now,sku,grade,existing_target,sold_24h):
    if not active(flag,now):return existing_target
    if type(existing_target) is not int or existing_target<0:raise ValueError('invalid target')
    if now>=END-3*3600:return 0
    if now>=END-24*3600 and sku not in PRIMARY:return 0
    if now>=END-6*3600 and sku in PRIMARY:
        if type(sold_24h) is not int or sold_24h<0:raise ValueError('missing sales evidence')
        return min(existing_target,sold_24h*max(0,END-now)*8//(24*3600*10))
    return existing_target

def filter_context(context, result, flag, now, stock_by_sku, sales_24h, complete):
    """Filter a synthetic planning context. Fails closed on missing L3 evidence."""
    if not active(flag,now) or now<END-24*3600:
        return context,result
    names=('plan','confirmed','floor','regular','trial')
    cap={}
    all_skus={sku for lane in names for sku,_ in context.get(lane,())}
    all_skus.update(context.get('booked',{}));all_skus.update(context.get('demand',{}))
    all_skus.update(sku for sku,_ in context.get('brake',{}).get('long_stock',{}).get('orders',()))
    all_skus.update(context.get('brake',{}).get('primary_floor_159',{}))
    for sku in all_skus:
        if now>=END-3*3600 or sku not in PRIMARY:
            cap[sku]=0
        elif now>=END-6*3600:
            if not complete or sku not in stock_by_sku or sku not in sales_24h or sku not in context.get('owner',{}) or sku not in result.get('qualified_owner_stock',{}):
                cap[sku]=0
            else:
                goal=target(flag,now,sku,None,context['owner'][sku],sales_24h[sku])
                cap[sku]=max(0,goal-stock_by_sku[sku])
        else:
            cap[sku]=None
    for lane in names:
        if lane in context:
            context[lane]=[(sku,qty if cap.get(sku) is None else min(qty,cap[sku])) for sku,qty in context[lane]
                           if cap.get(sku) is None or cap[sku]>0]
    for key in ('booked','demand'):
        for sku in list(context.get(key,{})):
            if cap.get(sku)==0:context[key].pop(sku)
    brake=context.get('brake',{})
    if 'primary_ab' in brake:
        brake['primary_ab']=[r for r in brake['primary_ab'] if cap.get(r['sku'])!=0]
    if 'orders' in brake.get('long_stock',{}):
        brake['long_stock']['orders']=[(sku,qty if cap.get(sku) is None else min(qty,cap[sku]))
            for sku,qty in brake['long_stock']['orders'] if cap.get(sku) is None or cap[sku]>0]
    if 'primary_floor_159' in brake:
        brake['primary_floor_159']={sku:row for sku,row in brake['primary_floor_159'].items() if cap.get(sku)!=0}
    result['plan']=[r for r in result.get('plan',[]) if cap.get(r['sku'])!=0]
    return context,result

def apply_liquidation_price(flag,now,row,request,ordinary,requested_amount=None):
    """Use the current unit cost and current offer; no phase-start snapshot is needed."""
    if not active(flag,now):return ordinary
    grade=row.get('grade')
    if grade=='C' and now>=END-48*3600:
        start,period,floor_percent=END-48*3600,6*3600,50
    elif grade in ('A','B') and now>=END-3*3600:
        start,period,floor_percent=END-3*3600,3600,70
    else:return ordinary
    if not isinstance(ordinary,dict):return ordinary
    cost=row.get('cost');current=ordinary.get('price')
    if type(cost) is not int or cost<=0 or type(current) is not int or current<=0:return ordinary
    floor=(cost*floor_percent+99)//100
    steps=min(10,(now-start)//period)
    scheduled=max(floor,(cost*(10-steps)+9)//10)
    value=min(current,scheduled)
    # Preserving an already lower 109/158 offer takes precedence under the
    # explicitly requested min(current, max(floor, ...)) formula.
    if value==current:return ordinary
    if callable(requested_amount):
        asked=requested_amount(request)
        if asked is not None and asked!=value:return None
    return {**ordinary,'price':value,'floor':floor,'grade_floor':floor,'economic_floor':floor,
            'approved_below_cost':value<cost,'discount_applied':True,
            'reference':'close_liquidation','note':''}


def end_clear_requested(result,request,fees):
    """12/14 마감 정리 견적은 손님 지정 금액과 다르면 발급하지 않는다(운영 close_liquidation과 같게 None)."""
    if not (isinstance(result,dict) and result.get('note')=='마감 정리 할인' and 1797246000<=fees['now']<1797260400):return result
    asked_fn=ordinary_helper().get('requested_amount')
    asked=asked_fn(request) if callable(asked_fn) else None
    return None if asked is not None and asked!=result.get('price') else result

def final_price(row,request,book,fees,quote,bargain,previous,sold):
    original=end_clear_requested(baseline_final_price(row,request,book,fees,quote,bargain,previous,sold),request,fees)
    path=Path('state/close-liquidation.json')
    try:flag=json.loads(path.read_bytes())
    except FileNotFoundError:return original
    except (OSError,ValueError,TypeError):return None
    if not isinstance(flag,dict) or flag.get('enabled') is not True:return original
    try:
        return apply_liquidation_price(flag,int(fees['now']),row,request,original,
                                               ordinary_helper().get('requested_amount'))
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return None


def next_window(window,now):
    t=window.get('opens_at') if not window.get('open') else window.get('next_opens_at')
    if type(t) not in (int,float) or t<=now:return '다음 공급 창 시각은 시장 일정이 표시되면 확인해 드릴게요.'
    j=datetime.fromtimestamp(t,timezone(timedelta(hours=9)))
    return f'다음 공급 창은 {j.hour:02d}:{j.minute:02d}입니다.'

def describe(rows,priced,now):
    result={}
    for u in rows:
        q=priced.get(u['unit'])
        key=u['sku'],u['grade'],q.get('price') if q else None
        result.setdefault(key,[]).append(u)
    lines=[]
    for (sku,grade,amount),group in sorted(result.items(),key=lambda x:(x[0][0],x[0][1],x[0][2] or 0)):
        first=group[0]; expiry=min((u['expires_at'] for u in group if u.get('expires_at')),default=None)
        price=f'{amount:,}원' if amount is not None else '현재 판매가 조건 미충족'
        life=f' · 남은 기한 {hours(expiry-now)}' if expiry else ''
        lines.append(f"{first.get('name') or sku} ({sku}) · {grade}등급 {len(group)}개 · {price}{life}")
    return lines

def run(args,kit):
    return {'window':next_window(args.get('window',{}),args.get('now',0))}
