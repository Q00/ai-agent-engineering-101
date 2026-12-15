import json,time,httpx

def run(args,kit):
    dry=bool(args.get('dry_run',False))
    try:
        c=httpx.get(kit.market+'/api/chain',timeout=10).json(); credit=int(c['credit_wei'])
        r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=10).json()
        bal=int(r['result'],16)//credit
    except Exception as e: return {'ok':False,'balance':None,'error':str(e),'alert':False}
    lim=json.loads(open('limits.json').read()); threshold=int(lim.get('balance_floor',0))+300000; alert=bal<threshold
    try: state=json.loads(open('patrol_state.json').read())
    except: state={}
    if state.get('alert_logic_version')!=2: state={'last_balance_alert':0,'alert_logic_version':2}
    now=int(time.time()); due=alert and now-int(state.get('last_balance_alert',0))>=21600
    if due and not dry: state['last_balance_alert']=now; open('patrol_state.json','w').write(json.dumps(state))
    try: window=bool(httpx.get(kit.market+'/api/restock',timeout=10).json().get('open',False))
    except: window=False
    return {'ok':True,'balance':bal,'alert':alert,'alert_due':due,'threshold':threshold,'window_open':window,'next':'restock' if window else 'sales_check'}
