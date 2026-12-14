import httpx, time

def run(args, kit):
    h={'authorization':'Bearer '+kit.token('shop')}
    base=kit.market
    def get(path):
        r=httpx.get(base+path,headers=h,timeout=6); return r.json()
    window=get('/api/restock'); now=time.time()
    if not window.get('open',False): return {'open':False,'window':window}
    cat=get('/api/catalog'); demand=get('/api/demand'); prices=get('/api/supply-prices')
    return {'open':True,'catalog':cat,'demand':demand,'prices':prices,'message':'창구와 가격을 확인했습니다. 실제 공급 결제는 각 SKU의 견적 확인 후 수행합니다.'}
