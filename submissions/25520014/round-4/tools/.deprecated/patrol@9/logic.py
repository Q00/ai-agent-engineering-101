import json,time,httpx

def run(args,kit):
    dry=bool(args.get('dry_run',False))
    try:
        c=httpx.get(kit.market+'/api/chain',timeout=10).json()
        credit=int(c['credit_wei'])
        rpc=c['rpc']
        r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=10).json()
        bal=int(r['result'],16)//credit
    except Exception as e:
        return {'ok':False,'balance':None,'error':str(e),'alert':False}
    lim=json.loads(open('limits.json').read())
    floor=int(lim.get('balance_floor',0)); threshold=floor+300000
    alert=bal<threshold
    state={'last_balance_alert':0}
    try: state.update(json.loads(open('patrol_state.json').read()))
    except: pass
    now=int(time.time()); should=alert and now-int(state.get('last_balance_alert',0))>=21600
    if should and not dry:
        state['last_balance_alert']=now
        open('patrol_state.json','w').write(json.dumps(state))
    rest=httpx.get(kit.market+'/api/restock',timeout=10).json()
    window=bool(rest.get('open',rest.get('is_open',False)))
    return {'ok':True,'balance':bal,'alert':alert,'alert_due':should,'threshold':threshold,'window_open':window,'next':'restock' if window else 'sales_check'}
