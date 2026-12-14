from runpy import run_path

def payable_ab(inventory, market, now, price, monotonic):
    fees={'now':now,'market_fee_bps':market.get('market_fee_bps'),
          'network_fee_credits':market.get('network_fee_credits')}
    if (type(fees['market_fee_bps']) is not int or not 0<=fees['market_fee_bps']<10000
            or type(fees['network_fee_credits']) is not int or fees['network_fee_credits']<0):
        return set(),{row.get('unit') for row in inventory}
    fees['network_fee_credits']=(fees['network_fee_credits']+1)//2
    priced={}
    unverified=set()
    for row in inventory:
        if not row.get('unit'):
            unverified.add(None)
            continue
        try:
            priced[row['unit']]=price(row,fees)
        except (OSError,ValueError,TypeError,KeyError,ImportError,AttributeError):
            unverified.add(row['unit'])
    monotonic([row for row in inventory if row.get('unit') in priced],priced)
    blocked=set()
    for unit,q in priced.items():
        if (not isinstance(q,dict) or not q.get('grade_eligible',True)
                or any(type(q.get(k)) is not int for k in ('price','floor','ceiling'))
                or not 0<q['floor']<=q['price']<=q['ceiling']):
            blocked.add(unit)
    return blocked,unverified


def checkout_ab(inventory, market, now):
    def tool(name):
        return run_path('tools/'+name+'/logic.py')
    pricing=tool('shop_checkout_pricing')
    quote=tool('shop_quote')['price']
    bargain=tool('shop_bargain')['decide']
    def price(row,fees):
        if not pricing['allowed'](row,{},now):
            return None
        return pricing['final_price'](row,{'text':''},{},fees,quote,bargain,None,set())
    return payable_ab(inventory,market,now,price,pricing['monotonic_prices'])



def run(args,kit):return {'mode':'current payable A/B units using existing checkout price'}
