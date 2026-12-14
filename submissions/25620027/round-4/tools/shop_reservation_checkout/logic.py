import fcntl,runpy
from pathlib import Path

TV='G7f82f04e'
SELL={'A':194000,'B':180000}


def load(name):
    return runpy.run_path('tools/'+name+'/logic.py')


def deliver(args,kit,root,now,get,reservation,scope=None):
    task=args.get('task_id')
    if not task or reservation['NEG'].search(str(args.get('text') or '')):return {}
    wanted=reservation['task_units'](root,task,now)
    if not wanted:return {}
    live=[u for u in get('/api/inventory')['units'] if u.get('unit') in wanted
          and reservation['visible'](u,now) and (u['sku']!=TV or u['grade'] in SELL)]
    if not live:return {}
    groups=[[sku] for sku in dict.fromkeys(u['sku'] for u in live) if scope is None or sku in scope]
    if not groups:return {}
    fulfillment=load('shop_fulfill')
    pricing=load('shop_checkout_pricing')
    quote=load('shop_quote')['price']
    def reserved_price(row,book,fees,previous,strict):
        actual=quote(row,book,fees,previous,strict)
        if row['sku']!=TV:return actual
        price=SELL[row['grade']]
        low=actual.get('economic_floor')
        if type(low) is not int:low=pricing['floor_amount'](row,actual,fees)
        if low>price or price>row['list_price']:
            return {**actual,'approved_below_cost':False,'reference':'reserved_tv','grade_floor':low,
                    'grade_ceiling':min(price,row['list_price']),'grade_eligible':False}
        return {**actual,'price':price,'grade_floor':low,'floor':low,'grade_ceiling':price,
                'approved_below_cost':False,'reference':'owner_price','grade_eligible':True,'note':''}
    def bargain(q,*_):
        return {'price':q['price']}
    with (root/'checkout-reservations.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        request=dict(groups=groups,trusted_groups=True,text='예약 입고',qty=max(1,len(live)))
        outcome=fulfillment['issue'](kit,task,request,live,{},None,now,root,get,pricing,reserved_price,bargain)
    data=outcome.get('data') or {}
    if not data.get('checkout_jwts'):
        return {}
    return {'reply':'예약하신 상품이 입고됐습니다.\n'+'\n'.join(outcome['lines']),
            'data':data,'state':'input_required'}


def run(args,kit):
    return {'ready_for_original_task':True,'tv_prices':SELL}
