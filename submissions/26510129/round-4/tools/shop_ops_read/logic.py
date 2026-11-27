import httpx,json,time

def run(args,kit):
    h={'authorization':'Bearer '+kit.token('shop')}; b=kit.market
    with httpx.Client(timeout=15) as c:
        def get(p):
            r=c.get(b+p,headers=h); r.raise_for_status(); return r.json()
        rest=get('/api/restock'); inv=get('/api/inventory'); dem=get('/api/demand')
    now=time.time()
    opens=rest.get('opens_at'); closes=rest.get('closes_at')
    def left(x):
        try: return max(0,int(float(x)-now))
        except: return None
    units=inv.get('units',[]) or []
    rows=[]
    for u in units:
        rows.append({'sku':u.get('sku'),'grade':u.get('grade'),'hours_left':u.get('hours_left',u.get('expires_in_hours',u.get('shelf_hours'))),'cost':u.get('cost')})
    if isinstance(dem,dict):
        items=dem.get('items',dem.get('demands',dem.get('households',[])))
    else: items=dem
    if not isinstance(items,list): items=[]
    top=items[:10]
    out={'restock':{'open':bool(rest.get('open',rest.get('is_open',False))),'opens_at':opens,'opens_in_seconds':left(opens),'closes_at':closes,'closes_in_seconds':left(closes)},'balance':inv.get('balance'),'stock_units':len(units),'stock_value_at_cost':sum(int(u.get('cost',0) or 0) for u in units),'stock':rows,'top_needs':top}
    status={'updated':int(time.time()),'shop_wallet':kit.address('shop'),'wallet_credits':inv.get('balance'),'stock_units':len(units),'stock_value_at_cost':out['stock_value_at_cost'],'sales_today':0,'revenue_today':0,'top_needs':top,'unmet_requests':[],'last_actions':['재입고 시각·잔액·재고·수요 요약 확인']}
    with open('app/status.json','w') as f: json.dump(status,f,ensure_ascii=False)
    text=json.dumps(out,ensure_ascii=False,separators=(',',':'))
    return out if len(text)<=2000 else {**out,'stock':rows[:20],'top_needs':top[:5]}
