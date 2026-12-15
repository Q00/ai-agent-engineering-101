import fcntl
import httpx
import time
import uuid
from runpy import run_path


def get_inventory(kit):
    response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15)
    response.raise_for_status()
    return response.json()['units']


def locked_call(args, kit, units, api, now, clock=None):
    mode = args.get('mode')
    quantity = args.get('quantity', 1)
    if type(quantity) is not int or quantity != 1:
        raise ValueError('checkout supports exactly one certified unit')
    unit, sku, grade = (args.get(k) for k in ('unit', 'sku', 'grade'))
    price, profit = args.get('price'), args.get('min_profit', 0)
    route = args.get('route', 'normal')
    if (mode not in ('hold','issue','commit') or not isinstance(unit,str) or not isinstance(sku,str)
            or grade not in ('A','B','C') or type(price) is not int or price<=0
            or type(profit) is not int or profit<0 or route not in ('normal','expiry')):
        raise ValueError('mode=hold|issue|commit, exact unit/sku/grade and valid price required')
    if mode in ('hold', 'commit') and (args.get('agreed') is not True or not isinstance(args.get('buyer'),str) or not args['buyer'].strip()):
        raise ValueError('agreed conditions and buyer reference required')
    if mode in ('issue', 'commit') and route!='normal':
        raise ValueError('use the approved expiry_discount issuance path')
    if mode == 'commit' and (args.get('ready') is not True or type(args.get('budget')) is not int
                             or args['budget'] < price or 'hold_ref' in args):
        raise ValueError('commit requires confirmed payment readiness and no existing hold reference')
    matching=[u for u in units if u.get('unit')==unit and u.get('sku')==sku and u.get('grade')==grade]
    if len(matching)!=1:
        raise ValueError('physical unit does not match')
    row=matching[0]
    if row.get('expires_at') and now>=row['expires_at']-3600:
        raise ValueError('invoice cutoff reached')
    net=price-price//100-210-int(row['cost'])
    if route=='normal' and net<profit:
        return {'error':'profit below minimum','net':net}
    with api['reservation_lock']():
        if clock:
            now=int(clock())
        if row.get('expires_at') and now>=row['expires_at']-3600:
            raise ValueError('invoice cutoff reached')
        state=api['journal']()
        listing=api['available_listing'](unit,sku,grade,price, allow_reserved=mode=='issue')
        if mode in ('hold', 'commit'):
            entry=api['create_hold'](state,unit,listing,row,now,route,args['buyer'],profit)
            if mode == 'hold':
                return {'unit':unit,'hold_ref':entry['reference'],'hold_until':entry['until'],
                        'card_synced':unit not in state['dirty']}
            reference = entry['reference']
        else:
            reference = args.get('hold_ref')
            entry = state['units'].get(unit)
        if not entry:
            raise ValueError('matching temporary reservation required')
        if net<entry.get('min_profit',0):
            return {'error':'profit below agreed floor','net':net}
        api['begin_issuance'](state,unit,entry,reference,price,route,args,now)
        ident=str(uuid.uuid4())
        payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,
                 'task':ident,'currency':'credits','iat':now,'unit':unit,'cert':row['cert'],
                 'claim':grade,'warranty_hours':0}
        if clock and (clock()>=entry['until'] or (row.get('expires_at') and clock()>=row['expires_at']-3600)):
            raise ValueError('reservation expired before signature; issuance state retained for review')
        token=kit.sign_jwt(payload,'shop')
        address = kit.address('shop')
        if verified_payload(token, address) != payload:
            raise ValueError('signer returned an invalid checkout; issuance retained for review')
        api['finish_issuance'](state,unit,token,address,now)
        return {'checkout_jwt':token,'net_before_storage':net,'reservation':'signed'}


def verified_payload(token, address):
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path('runtime/v5.2').resolve()))
    from market_kit import jwt_payload
    return jwt_payload(token, address)


def run(args,kit):
    try:
        api=run_path('tools/reservation_safety/logic.py')
        return locked_call(args,kit,get_inventory(kit),api,int(time.time()),time.time)
    except (KeyError,ValueError,TypeError,OSError,httpx.HTTPError) as exc:
        return {'error':str(exc)}
