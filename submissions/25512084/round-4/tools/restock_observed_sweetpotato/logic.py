import httpx
SKU='G010b96aa'
PRICE=6900
MAX_TOTAL=5521

def run(args,kit):
    if kit.testing:
        return {'ok': True, 'sku': SKU, 'max_total': MAX_TOTAL, 'profit_at_limit': PRICE-PRICE//100-210-MAX_TOTAL}
    base=kit.market.rstrip('/')
    headers={'authorization':'Bearer '+kit.token('shop')}
    try:
        with httpx.Client(timeout=15) as c:
            r=c.post(base+'/api/supply',headers=headers,json={'sku':SKU,'qty':1})
            if r.status_code != 402:
                return {'ok':False,'stage':'quote','status':r.status_code,'evidence':r.text[:1000]}
            q=r.json()
            total=int(q.get('total',-1))
            quote=q.get('quote')
            pay=q.get('pay') or {}
            if total<0 or not quote or not pay.get('to') or not pay.get('wei') or not pay.get('data'):
                return {'ok':False,'stage':'quote','evidence':q}
            if total>MAX_TOTAL:
                return {'ok':False,'bought':False,'reason':'minimum_net_profit_not_met','quoted_total':total,'max_total':MAX_TOTAL,'expected_profit':PRICE-PRICE//100-210-total}
            tx=kit.pay(pay['to'],str(pay['wei']),pay['data'],role='shop')
            if not tx or tx=='0x':
                return {'ok':False,'stage':'payment','quoted_total':total,'tx_hash':tx}
            r=c.post(base+'/api/supply',headers=headers,json={'quote':quote,'tx_hash':tx})
            try:
                result=r.json()
            except Exception:
                result={'body':r.text[:1000]}
            if r.status_code>=400:
                return {'ok':False,'stage':'finalize','status':r.status_code,'tx_hash':tx,'evidence':result}
            return {'ok':True,'bought':True,'sku':SKU,'quoted_total':total,'expected_profit':PRICE-PRICE//100-210-total,'tx_hash':tx,'result':result}
    except Exception as e:
        return {'ok':False,'stage':'exception','error':str(e)[:400]}
