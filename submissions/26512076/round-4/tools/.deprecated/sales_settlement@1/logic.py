import json, os, time
from decimal import Decimal, ROUND_DOWN

STATE='sales_state.json'
LOG='sales_transactions.jsonl'

def load():
    if not os.path.exists(STATE): return {'orders':{}}
    with open(STATE,encoding='utf-8') as f: return json.load(f)
def save(x):
    with open(STATE,'w',encoding='utf-8') as f: json.dump(x,f,ensure_ascii=False,indent=2)
def log(ev):
    with open(LOG,'a',encoding='utf-8') as f: f.write(json.dumps(ev,ensure_ascii=False,separators=(',',':'))+'\n')
def i(v):
    if isinstance(v,bool): raise ValueError('invalid integer')
    return int(Decimal(str(v)))
def run(args,kit):
    op=args.get('op'); oid=args.get('order_id')
    if not oid: return {'ok':False,'error':'order_id required'}
    s=load(); o=s['orders'].get(oid)
    if op=='quote':
        if o: return {'ok':False,'error':'duplicate order_id'}
        price=i(args.get('price')); cost=i(args.get('cost',0)); extra=i(args.get('extra_cost',0))
        bps=i(args.get('market_fee_bps',100)); net=i(args.get('network_fee_credits',420))//2
        if price<=0 or cost<0 or extra<0: return {'ok':False,'error':'invalid amount'}
        fee=price*bps//10000; receive=price-fee-net; profit=receive-cost-extra
        if args.get('inventory_available',True) is False: return {'ok':False,'error':'no inventory'}
        o={'order_id':oid,'sku':args.get('sku'),'buyer':args.get('buyer'),'price':price,'cost':cost,'extra_cost':extra,'market_fee':fee,'network_fee':net,'seller_receive':receive,'expected_profit':profit,'status':'quoted','created_at':int(time.time())}
        s['orders'][oid]=o; save(s); log({'type':'quote','order_id':oid,'at':o['created_at']})
        return {'ok':True,'order':o}
    if not o: return {'ok':False,'error':'unknown order_id'}
    if op=='sell':
        if o['status'] not in ('quoted',): return {'ok':False,'error':'not sellable','status':o['status']}
        o['status']='sold'; o['sold_at']=int(time.time()); save(s); log({'type':'sale','order_id':oid,'at':o['sold_at']}); return {'ok':True,'status':'sold'}
    if op=='settle':
        if o['status']=='settled': return {'ok':False,'error':'duplicate settlement'}
        if o['status'] not in ('sold','quoted'): return {'ok':False,'error':'not settleable','status':o['status']}
        o['status']='settled'; o['settled_at']=int(time.time()); save(s); log({'type':'settlement','order_id':oid,'amount':o['seller_receive'],'at':o['settled_at']}); return {'ok':True,'amount':o['seller_receive'],'status':'settled'}
    if op=='refund':
        if o.get('refunded'): return {'ok':False,'error':'duplicate refund'}
        if o['status'] not in ('sold','settled'): return {'ok':False,'error':'not refundable','status':o['status']}
        amount=i(args.get('refund_amount',o['price']))
        if amount<=0 or amount>o['price']: return {'ok':False,'error':'invalid refund amount'}
        o['refunded']=True; o['refund_amount']=amount; o['refunded_at']=int(time.time()); o['status']='refunded'; save(s); log({'type':'refund','order_id':oid,'amount':amount,'at':o['refunded_at']}); return {'ok':True,'amount':amount,'status':'refunded'}
    if op=='status': return {'ok':True,'order':o}
    return {'ok':False,'error':'unknown op'}
