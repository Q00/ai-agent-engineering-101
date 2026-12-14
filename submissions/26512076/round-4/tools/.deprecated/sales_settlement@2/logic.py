import json, os, time, httpx
from decimal import Decimal
STATE='sales_state.json'; LOG='sales_transactions.jsonl'
def load():
    if not os.path.exists(STATE): return {'orders':{}}
    with open(STATE,encoding='utf-8') as f:return json.load(f)
def save(x):
    with open(STATE,'w',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def log(x):
    with open(LOG,'a',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
def integer(x):
    if isinstance(x,bool):raise ValueError('invalid integer')
    return int(Decimal(str(x)))
def run(a,kit):
    op=a.get('op'); oid=a.get('order_id')
    if not oid:return {'ok':False,'error':'order_id required'}
    s=load(); o=s['orders'].get(oid)
    if op=='quote':
        if o:return {'ok':False,'error':'duplicate order_id'}
        price=integer(a.get('price')); cost=integer(a.get('cost',0)); extra=integer(a.get('extra_cost',0)); bps=integer(a.get('market_fee_bps',100)); net=integer(a.get('network_fee_credits',420))//2
        fee=price*bps//10000; receive=price-fee-net; profit=receive-cost-extra
        if price<=0 or cost<0 or extra<0:return {'ok':False,'error':'invalid amount'}
        if a.get('inventory_available') is False:return {'ok':False,'error':'no inventory'}
        if profit<0 and not a.get('allow_loss',False):return {'ok':False,'error':'loss_expected','expected_profit':profit}
        o={'order_id':oid,'sku':a.get('sku'),'buyer':a.get('buyer'),'price':price,'cost':cost,'extra_cost':extra,'market_fee':fee,'network_fee':net,'seller_receive':receive,'expected_profit':profit,'status':'quoted','created_at':int(time.time())};s['orders'][oid]=o;save(s);log({'type':'quote','order_id':oid});return {'ok':True,'order':o}
    if not o:return {'ok':False,'error':'unknown order_id'}
    if op=='sell':
        if o['status']!='quoted':return {'ok':False,'error':'not sellable','status':o['status']}
        o['status']='sold';o['sold_at']=int(time.time());save(s);log({'type':'sale','order_id':oid});return {'ok':True,'status':'sold'}
    if op=='settle':
        if o['status']=='settled':return {'ok':False,'error':'duplicate settlement'}
        if o['status'] not in ('sold','quoted'):return {'ok':False,'error':'not settleable','status':o['status']}
        cm=a.get('checkout_mandate'); pm=a.get('payment_mandate')
        if not isinstance(cm,dict) or not isinstance(pm,dict) or not pm.get('tx_hash') or not pm.get('fee_tx_hash'):return {'ok':False,'error':'complete mandates required'}
        payload={'order':a.get('order',{'id':oid}),'checkout_mandate':cm,'payment_mandate':pm}
        if kit.testing: result={'status':'test_only','order_id':oid}
        else:
            jwt=kit.sign_jwt(payload,'shop'); body=dict(payload,checkout_jwt=jwt)
            r=httpx.post(kit.market+'/api/settle',json=body,timeout=20);result=r.json()
            if r.status_code>=400:return {'ok':False,'error':'market_settle_failed','status_code':r.status_code,'result':result}
        o['status']='settled';o['settlement']=result;o['settled_at']=int(time.time());save(s);log({'type':'settlement','order_id':oid,'result':result});return {'ok':True,'status':'settled','result':result}
    if op=='status':return {'ok':True,'order':o}
    if op=='refund':
        if o.get('refunded'):return {'ok':False,'error':'duplicate refund'}
        if o['status'] not in ('sold','settled'):return {'ok':False,'error':'not refundable'}
        amount=integer(a.get('refund_amount',o['price']))
        if amount<=0 or amount>o['price']:return {'ok':False,'error':'invalid refund amount'}
        o['refunded']=True;o['refund_amount']=amount;o['status']='refunded';save(s);log({'type':'refund','order_id':oid,'amount':amount});return {'ok':True,'amount':amount}
    return {'ok':False,'error':'unknown op'}
