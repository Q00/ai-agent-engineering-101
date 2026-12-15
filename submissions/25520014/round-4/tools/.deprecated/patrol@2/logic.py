import httpx, json, os, time

def run(args, kit):
    dry=bool(args.get('dry_run',False))
    w=httpx.get(kit.market+'/api/restock',timeout=10); w.raise_for_status(); win=w.json()
    c=httpx.get(kit.market+'/api/chain',timeout=10); c.raise_for_status(); chain=c.json()
    wei=chain.get('credit_wei',0)
    try: balance=int(wei)//10**18
    except: balance=0
    try:
        lim=json.load(open('limits.json'))
        floor=int(lim.get('balance_floor',0))
    except: floor=0
    threshold=floor+300000; alert=balance<threshold
    now=int(time.time()); state={}
    if os.path.exists('patrol_state.json'):
        try: state=json.load(open('patrol_state.json'))
        except: state={}
    last=int(state.get('last_balance_alert',0) or 0)
    notify=alert and now-last>=21600
    if notify and not dry:
        with open('patrol_state.json','w') as f: json.dump({'last_balance_alert':now},f)
    return {'open':win['open'],'opens_at':win['opens_at'],'next_action':'restock' if win['open'] else 'sales_check -> price_tool -> forum_post -> write_card if stock changed','warning':'도구 간 호출 인터페이스가 없어 순찰 단계는 직접 실행해야 합니다.','balance':balance,'balance_floor':floor,'alert':alert,'notify':notify,'alert_threshold':threshold,'checked_at':now}
