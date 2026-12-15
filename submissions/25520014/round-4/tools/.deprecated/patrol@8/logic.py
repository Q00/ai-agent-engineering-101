import httpx,json,os,time

def run(args,kit):
    dry=bool(args.get('dry_run',False)); now=int(time.time())
    w=httpx.get(kit.market+'/api/restock',timeout=10); w.raise_for_status(); win=w.json()
    c=httpx.get(kit.market+'/api/chain',timeout=10); c.raise_for_status(); ch=c.json()
    bal=None; err=None
    try:
        r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=10); r.raise_for_status()
        raw=r.json().get('result')
        if raw is None: raise ValueError('missing RPC result')
        bal=int(raw,16)//int(ch['credit_wei'])
    except Exception as e: err=str(e)
    try: floor=int(json.load(open('limits.json'))['balance_floor'])
    except Exception: floor=0
    threshold=floor+300000; alert=bal is not None and bal<threshold
    state={}
    if os.path.exists('patrol_state.json'):
        try: state=json.load(open('patrol_state.json'))
        except Exception: state={}
    last=int(state.get('last_balance_alert',0) or 0)
    notify=bool(alert and now-last>=21600)
    if notify and not dry:
        with open('patrol_state.json','w') as f: json.dump({'last_balance_alert':now},f)
    return {'open':win.get('open'),'opens_at':win.get('opens_at'),'next_action':'restock' if win.get('open') else 'sales_check -> price_tool -> forum_post -> write_card if stock changed','balance':bal,'balance_floor':floor,'alert':alert,'notify':notify,'alert_threshold':threshold,'error':err,'checked_at':now}