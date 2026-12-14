import runpy

def checkout_prices(units,chain,prices,quote,policy,fulfill,bargain,root,now,include_nonfood=False):
    request={'qty':1,'text':'한 개'}
    fees={'market_fee_bps':int(chain['market_fee_bps']),
          'network_fee_credits':(int(chain['network_fee_credits'])+1)//2,'now':now}
    inventory=[u for u in units if fulfill['sale_life'](u,request['text'],now)]
    sold=set(fulfill['read'](root/'market-sold-skus.json',{}).get('skus') or [])
    quoted={}
    for u in inventory:
        try:
            quoted[u['unit']]=policy['final_price'](u,request,prices,fees,quote,bargain,None,sold)
        except (TypeError,ValueError,KeyError):
            quoted[u['unit']]=None
    if (root/'reservation-discount-trial.json').is_file():
        book=runpy.run_path('tools/shop_reservation_trial_book/logic.py')
        discounts=book['books_for_sale'](root,now)
        if discounts:
            for u in inventory:
                quoted[u['unit']]=book['public_price'](root,u,quoted.get(u['unit']),now,discounts)
    policy['monotonic_prices'](inventory,quoted)
    reservations=fulfill['read'](root/'checkout-reservations.json',{})
    groups={}
    for u in inventory:
        q=quoted.get(u['unit'])
        if (u['grade'] not in ('A','B') or (not include_nonfood and u.get('kind')!='food')
                or not u.get('cert') or not q or q.get('near_disposal_45')
                or reservations.get(u['unit'],{}).get('until',0)>now):
            continue
        groups.setdefault((u['sku'],u['grade']),[]).append({**u,'price':q['price']})
    rows=[]
    for group in groups.values():
        # The issuer takes the first-expiring unit within the chosen SKU and grade.
        group.sort(key=lambda u:(u.get('expires_at') or float('inf'),u['unit']))
        first=group[0]
        rows.extend({**u,'forum_first_issue':u is first} for u in group)
    return rows

def run(args,kit):
    return {'mode':'same checkout pricing and live unheld inventory'}
