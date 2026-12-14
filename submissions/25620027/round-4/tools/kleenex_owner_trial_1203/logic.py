"""One authorized Ge7c7a1f6 unit, using the existing supply protocol."""
import fcntl
from hashlib import sha256
import json
import os
from math import isfinite
from pathlib import Path
import runpy
import time

import httpx

SKU = 'Ge7c7a1f6'
DAY = '2026-12-03'
JOURNAL = 'kleenex-owner-1203.json'
# 147: two scheduled supply windows on 12/04, sharing the original one-attempt journal.
APPROVED_WINDOWS = ((1796373480, 1796374200), (1796374680, 1796375400))
START = 1796373480
EXPIRES = 1796375580
PAY_CEILING = 25000


def read(path, default):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return default


def quote_grade(response, cap, catalog, fees, medians, owner, economic, now, end):
    if response.status_code != 402:
        return 'quote_unavailable', {}
    quote = response.json()
    rows = quote.get('units')
    if not quote.get('quote') or not isinstance(rows, list) or len(rows)!=1 or not isinstance(rows[0], dict):
        return 'unknown_quote_units', {}
    unit = rows[0]
    grade, cost, expires = unit.get('grade'), unit.get('cost'), unit.get('expires_at')
    fact = {'grade': grade, 'cost':cost, 'total':quote.get('total'),
            'quote_sha256':sha256(quote['quote'].encode()).hexdigest()}
    if grade not in ('A','B') or unit.get('sku',SKU) != SKU:
        return 'not_ab_one_unit', fact
    if type(cost) is not int or cost<=0 or quote.get('goods') != cost:
        return 'unproved_unit_cost', fact
    if catalog.get('kind')=='food' or expires is not None and (
            type(expires) not in (int,float) or not isfinite(expires) or expires<=now):
        return 'invalid_nonfood_unit', fact
    total=quote.get('total')
    if type(total) is not int or not 0<total<=cap:
        return 'quote_above_existing_cap', fact
    price=economic['pricing']({**unit,'sku':SKU},catalog,fees,1,medians,owner)
    fact['floor']=price.get('floor')
    fact['market_cap']=price.get('market_cap')
    fact['owner_price']=price.get('owner_price')
    if price.get('decision')!='eligible':
        return price.get('decision','price_not_verified'),fact
    if end-now<=30:
        return 'not_enough_time',fact
    return None,fact


def write(path,data):
    stage=path.with_suffix('.tmp')
    with stage.open('w', encoding='utf-8') as stream:
        json.dump(data,stream,ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    stage.replace(path)


def load_tool(name):
    return runpy.run_path(f'tools/{name}/logic.py')


def run(args, kit):
    if args != {'op':'owner_trial_1203'}:
        return {'state':'invalid_operation'}
    root=Path('state')
    if not START<=time.time()<EXPIRES:
        return {'state':'approval_expired_or_not_started'}
    with (root/'home-stock.lock').open('a') as lock, httpx.Client(
            base_url=kit.market,timeout=5,trust_env=False,follow_redirects=False) as client:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return {'state':'regular_supply_busy'}
        journal=root/JOURNAL
        if journal.exists():
            return read(journal,{})
        if (root/'supply-payment.json').is_file() or list((root/'home-pay').glob('*/supply-payment.json')):
            return {'state':'existing_supply_pending'}
        headers={'Authorization':'Bearer '+kit.token('shop')}

        def get(route):
            result=client.get(route,headers=headers if route=='/api/inventory' else None)
            result.raise_for_status()
            return result.json()

        now=time.time()
        win=get('/api/restock')
        slot,end=win['opens_at'],win['closes_at']
        previous=read(root/'restock-windows.json',{}).get(str(slot),{})
        if not any(first<=slot<last for first,last in APPROVED_WINDOWS):
            return {'state':'outside_approved_supply_window','slot':slot}
        if not win.get('open') or end-now<=50 or previous.get('complete') is not True:
            return {'state':'awaiting_regular_supply_and_safe_window','slot':slot}
        inventory=get('/api/inventory')['units']
        if any(r.get('sku')==SKU and r.get('grade') in ('A','B') and r.get('status','stock')=='stock' and (
                r.get('expires_at') is None or r['expires_at']>now) for r in inventory):
            return {'state':'target_already_met','slot':slot}
        owner_list=read(root/'owner-buy-list.json',[])
        if not any(r.get('sku')==SKU and r.get('mode','target')=='target' and r.get('qty')==1 for r in owner_list):
            return {'state':'target_no_longer_one','slot':slot}
        trials=read(root/'long-restock-zero-trials.json',{})
        if trials.get('kleenex_refund_stop'):
            return {'state':'refund_stop','slot':slot}
        normal=load_tool('restock_long_stock')
        catalog=get('/api/catalog')
        goods=next((x for x in catalog if x.get('sku')==SKU),{})
        if goods.get('kind') not in ('goods','nonfood','non-food'):
            return {'state':'nonfood_catalog_unconfirmed','slot':slot}
        owner_skus={r['sku'] for r in owner_list if isinstance(r.get('sku'),str)}
        stocked,_=normal['inventory_basis'](inventory,owner_skus & normal['long_skus'](catalog),now)
        if stocked is None:
            return {'state':'inventory_cap_unproved','slot':slot}
        coin,ledger,policy,pricer=map(load_tool,('market_coin','supply_ledger','restock_stock_policy','shop_quote'))
        eval_quote=load_tool('restock_quote_economics')
        plan,_=load_tool('restock_window_plan')['planning'](
            {'op':'plan'},kit,root,get,client.post,client.post,(coin,ledger,policy,pricer['price']),
            floor_tool=load_tool('restock_core_floor'),final_policy=load_tool('restock_final_policy'))
        limit,spent=plan.get('limit'),plan.get('spent')
        if not all(type(value) is int and value>=0 for value in (limit,spent)):
            return {'state':'existing_cap_unproved','slot':slot}
        long_window=read(root/'long-restock-safety.json',{})
        if long_window.get('reason'):
            return {'state':'long_lane_safety_stop','slot':slot}
        score=read(root/'long-restock-scorecard.json',{})
        score_items=normal['recover_scorecard'](root,score)
        profits=[v['net_credits'] for v in score_items.values() if type(v.get('net_credits')) in (int,float)]
        if not -60<=now-score.get('at',0)<=22500 or not profits or sum(profits)<0:
            return {'state':'long_lane_scorecard_unproved','slot':slot}
        home=read(root/'home-stock.json',{})
        if time.time()-home.get('last_quote',0)<10.2:
            return {'state':'official_quote_spacing','slot':slot}
        rolling=sum(e['data']['qty'] for e in policy['extras']()['history'](ledger,get,now-3601)
                    if e.get('kind')=='supply' and e['ts']>=now-3600 and e['data'].get('shop')==kit.name)
        if policy['cap_qty'](rolling,1,True)!=1:
            return {'state':'existing_quantity_cap','slot':slot}
        cap=min(limit-spent,normal['CAP']-stocked,PAY_CEILING)
        reference=read(root/'c-prevention-market.json',{})
        if cap<=0 or not -60<=now-reference.get('at',0)<=900 or SKU not in reference.get('medians',{}):
            return {'state':'headroom_or_market_cap_unproved','slot':slot,'headroom':cap}
        fees=get('/api/chain')
        owner=eval_quote['owner_prices'](read(root/'owner-prices.json',[]))
        scope=root/'home-pay'/SKU
        one={'sku':SKU,'qty':1}
        fact={'state':'attempt_started','slot':slot,'at':int(time.time()),'cap':cap}
        if min(end, EXPIRES)-time.time()<=35:
            return {'state':'not_enough_time','slot':slot}
        with journal.open('x',encoding='utf-8') as stream:
            json.dump(fact,stream)
            stream.flush()
            os.fsync(stream.fileno())

        def post(body):
            if body.get('sku') is not None and (body!=one or min(end, EXPIRES)-time.time()<=30):
                return httpx.Response(422,json={'error':'scope_or_time'})
            response=client.post('/api/supply',json=body,headers=headers)
            if body==one:
                reason,details=quote_grade(response,cap,goods,fees,reference['medians'],owner,eval_quote,time.time(),end)
                fact.update(details)
                if reason:
                    return httpx.Response(422,json={'error':reason})
            return response

        try:
            answer=coin['supply'](post,get,kit,scope,one,cap,goods_cap=cap)
            payload=answer.json()
        except (OSError,ValueError,httpx.RequestError):
            write(journal,{**fact,'state':'uncertain_read_chain_before_any_action'})
            return read(journal,{})
        result={**fact,'state':'confirmed_response' if answer.status_code==200 else 'not_purchased',
                'http_status':answer.status_code,'reason':payload.get('error')}
        if answer.status_code==200:
            result['tx_hash']=payload.get('tx_hash')
            result['received']=len(payload.get('units',[]))
        write(journal,result)
        return result
