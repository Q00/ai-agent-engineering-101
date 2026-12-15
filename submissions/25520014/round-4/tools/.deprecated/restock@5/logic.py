import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/api/restock',timeout=15); r.raise_for_status()
 return {'window':r.json(),'blocked':True,'reason':'잔고와 구매 한도 및 시험품 재구매 검증 미완료'}