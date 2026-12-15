import json,time,httpx

def run(args,kit):
    dry=bool(args.get('dry_run',False))
    try:
        c=httpx.get(kit.market+'/api/chain',timeout=10).json()
        credit=int(c['credit_wei'])
        q={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']}
        r=httpx.post('https://rpc-testnet.maroo.io',json=q,timeout=10).json()
        raw=r.get('result')
        if not isinstance(raw,str): raise ValueError('eth_getBalance result missing')
        bal=int(raw,16)//credit
    except Exception as e:
        return {'ok':False,'balance':None,'alert':False,'alert_due':False,'error':str(e)}
    try:
        lim=json.loads(open('limits.json').read())
        threshold=int(lim.get('balance_floor',0))+300000
    except Exception as e:
        return {'ok':False,'balance':bal,'alert':False,'alert_due':False,'error':'limits: '+str(e)}
    alert=bal<threshold
    try: state=json.loads(open('patrol_state.json').read())
    except Exception: state={}
    if state.get('alert_logic_version')!=3:
        state={'last_balance_alert':0,'alert_logic_version':3}
    now=int(time.time())
    due=alert and now-int(state.get('last_balance_alert',0))>=21600
    if due and not dry:
        state['last_balance_alert']=now
        with open('patrol_state.json','w') as f: json.dump(state,f)
    try:
        window=bool(httpx.get(kit.market+'/api/restock',timeout=10).json().get('open',False))
    except Exception: window=False
    return {'ok':True,'balance':bal,'alert':alert,'alert_due':due,'threshold':threshold,'window_open':window,'next':'restock' if window else 'sales_check','dry_run':dry}
