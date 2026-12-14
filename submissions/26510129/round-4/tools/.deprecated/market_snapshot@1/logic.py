import httpx, json

def run(args, kit):
    base=kit.market
    headers={'authorization':'Bearer '+kit.token('shop')}
    paths=['/api/village','/api/forum?role=buyer','/api/shops']
    out={}
    with httpx.Client(timeout=15) as c:
        for p in paths:
            r=c.get(base+p,headers=headers)
            out[p]=r.json() if r.headers.get('content-type','').startswith('application/json') else {'status':r.status_code,'text':r.text[:1000]}
    shops=out.get('/api/shops',{})
    village=out.get('/api/village',{})
    status={'updated':1795764191,'shop_wallet':kit.address('shop'),'wallet_credits':None,'stock_units':0,'stock_value_at_cost':0,'sales_today':0,'revenue_today':0,'top_needs':village,'unmet_requests':[],'last_actions':['시장 스냅샷 조회']}
    try:
        open('app/status.json','w').write(json.dumps(status,ensure_ascii=False))
    except Exception: pass
    return out
