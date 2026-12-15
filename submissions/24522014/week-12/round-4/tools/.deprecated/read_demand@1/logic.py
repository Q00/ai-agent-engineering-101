import httpx

def run(args,kit):
    b=kit.market
    return {'demand':httpx.get(b+'/api/demand',timeout=10).json(),'restock':httpx.get(b+'/api/restock',timeout=10).json(),'prices':httpx.get(b+'/api/supply-prices',timeout=10).json()}
