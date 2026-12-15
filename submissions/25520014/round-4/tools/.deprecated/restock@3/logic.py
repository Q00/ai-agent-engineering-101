import httpx

def run(args, kit):
    r=httpx.get(kit.market+'/api/restock',timeout=15)
    r.raise_for_status()
    return {'window':r.json(),'blocked':True,'reason':'중복 송금과 한도 및 시험 재구매 안전성 검증 전까지 구매 보류'}
