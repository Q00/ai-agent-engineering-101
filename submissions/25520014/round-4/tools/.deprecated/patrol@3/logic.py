import httpx, json, os, time

def run(args, kit):
    dry=bool(args.get('dry_run',False))
    w=httpx.get(kit.market+'/api/restock',timeout=10); w.raise_for_status(); win=w.json()
    c=httpx.get(kit.market+'/api/chain',timeout=10); c.raise_for_status(); chain=c.json()
    balance=None; err=None
    try:
        rpc=chain.get('rpc')
        u=rpc if isinstance(rpc,str) and rpc.startswith('http') else 'https://rpc-testnet.maroo.io'
        rr=httpx.post(u,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=10)
        rr.raise_for_status(); hx=rr.json().get('result')
        balance=int(hx,16)//int(chain['credit_wei'])
    except Exception as e: err=str(e)
    try: floor=int(json.load(open('limits.json')).get('balance_floor',0))
    except Exception: floor=0
    threshold=floor+300000; alert=balance is not None and balance<threshold
    now=int(time.time()); state={}
    if os.path.exists('patrol_state.json'):
        try: state=json.load(open('patrol_state.json'))
        except Exception: state={}
    last=int(state.get('last_balance_alert',0) or 0); notify=alert and now-last>=21600
    if notify and not dry:
        with open('patrol_state.json','w') as f: json.dump({'last_balance_alert':now},f)
    return {'open':win['open'],'opens_at':win['opens_at'],'next_action':'restock' if win['open'] else 'sales_check -> price_tool -> forum_post -> write_card if stock changed','balance':balance,'balance_floor':floor,'alert':alert,'notify':notify,'alert_threshold':threshold,'error':err,'checked_at':now}
