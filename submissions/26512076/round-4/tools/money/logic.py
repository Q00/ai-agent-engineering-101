import json, datetime
from decimal import Decimal
import httpx

def run(args, kit):
    if args.get('op')=='refresh':
        r=httpx.get(kit.market.rstrip('/')+'/api/chain',timeout=20); r.raise_for_status(); x=r.json()
        p={k:x[k] for k in ('credit_wei','market_fee_bps','network_fee_credits')}; p['observed_at']=datetime.datetime.now(datetime.timezone.utc).isoformat(); p['source']='market /api/chain'
        if not kit.testing:
            with open('money_policy.json','w',encoding='utf-8') as f: json.dump(p,f,ensure_ascii=False)
        return p
    cw=int(args['credit_wei']); assert cw>0
    result={}
    for key,mult in [('tok_rw',10**18),('credits',cw),('wei',1)]:
        if key in args:
            n=Decimal(str(args[key]))*mult
            if n!=n.to_integral_value() or n<0: raise ValueError('amount must be nonnegative integer wei')
            wei=int(n); result.update(wei=str(wei),tok_rw=str(Decimal(wei)/Decimal(10**18)),credits=str(Decimal(wei)/Decimal(cw))); break
    if 'price' in args:
        price=int(args['price']); cost=int(args.get('cost',0)); extra=int(args.get('extra_cost',0)); fee=price*int(args['market_fee_bps'])//10000+int(args['network_fee_credits'])//2
        result.update(seller_fee=fee,net=price-fee,profit=price-fee-cost-extra)
    return result
