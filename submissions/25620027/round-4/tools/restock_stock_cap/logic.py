from collections import Counter

def limit_plan(plan,catalog,inventory,owner,raw,sales,receipts,now,protected=()):
    protected=set(protected)
    info={row['sku']:row for row in catalog}
    c_stock=Counter(u['sku'] for u in inventory if u.get('status','stock')=='stock'
                    and u.get('grade')=='C' and u.get('sku')
                    and (u.get('expires_at') is None or (type(u['expires_at']) in (int,float)
                         and u['expires_at']>=now+86400)))
    egg='Gab7c8b3d'
    sold_out=Counter()
    for row in receipts:sold_out[row['sku']]+=row['qty']
    filtered=[];blocked={}
    for sku,qty in plan:
        item=info[sku]
        target=owner.get(sku) or min(3,raw[sku]+qty)
        long_food=(sku not in (egg,'G02f9f99c') and item.get('kind')=='food'
                   and (item.get('shelf_hours') or 0)>=168)
        if sku not in protected and not long_food and target and 2*c_stock[sku]>=target:
            blocked[sku]={'reason':'c_stock_cap','c':c_stock[sku],'target':target}
            continue
        if item.get('kind')=='food' and item.get('shelf_hours')==24 and sales[sku]<5:
            blocked[sku]={'reason':'24h_min_market_sales','market_6h':sales[sku]}
            continue
        limited=sku==egg or sku in protected
        if limited:qty=min(qty,max(0,3-sold_out[sku]))
        if qty:filtered.append((sku,qty))
        elif limited:blocked[sku]={'reason':'three_per_window'}
    return filtered,blocked


def run(args,kit):
    return {'policy':'long C stock counts'}
