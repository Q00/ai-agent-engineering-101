import json,time,httpx

def run(args,kit):
    dry=bool(args.get('dry_run',False))
    try:
        c=httpx.get(kit.market+'/api/chain',timeout=10).json()
        credit=int(c['credit_wei'])
        q={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']}
        z=httpx.post('https://rpc-testnet.maroo.io',json=q,timeout=10).json().get('result')
        if not isinstance(z,str): raise ValueError('eth_getBalance result missing')
        bal=int(z,16)//credit
    except Exception as e:
        return {'ok':False,'balance':None,'alert':False,'alert_due':False,'error':str(e),'dry_run':dry}
    try:
        threshold=int(json.load(open('limits.json'))['balance_floor'])+300000
    except Exception as e:
        return {'ok':False,'balance':bal,'alert':False,'alert_due':False,'error':'limits: '+str(e),'dry_run':dry}
    try: state=json.load(open('patrol_state.json'))
    except Exception: state={}
    now=int(time.time()); alert=bal<threshold
    due=alert and now-int(state.get('last_balance_alert',0))>=21600
    if due and not dry:
        state['last_balance_alert']=now
        json.dump(state,open('patrol_state.json','w'))
    try:
        w=httpx.get(kit.market+'/api/restock',timeout=10).json()
        opened=bool(w.get('open',False)); opens=int(w.get('opens_at',0))
    except Exception:
        opened=False; opens=0
    soon=(not opened and opens>now and opens-now<=300)
    sleep_s=(opens-now+5 if not opened and opens>now else 300)
    return {'ok':True,'balance':bal,'alert':alert,'alert_due':due,'threshold':threshold,'window_open':opened,'window_opens_in_s':max(0,opens-now),'next':'restock' if opened or soon else 'sales_check','sleep_seconds':sleep_s,'dry_run':dry}
