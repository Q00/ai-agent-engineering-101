import json
import httpx

def run(args, kit):
    try:
        with open('policy.json','r',encoding='utf-8') as f:
            policy=json.load(f)
        if not isinstance(policy,dict):
            return {'ok':False,'error':'정책 형식이 객체가 아니어서 입고를 중단했습니다'}
    except Exception as e:
        return {'ok':False,'error':'policy.json을 읽을 수 없어 입고를 중단했습니다','detail':str(e)}
    if policy.get('allow_restock',False) is not True:
        return {'ok':False,'error':'정책에서 입고를 허용하지 않아 중단했습니다'}
    sku=args.get('sku') if isinstance(args,dict) else None
    try: qty=int(args.get('qty',0))
    except Exception: return {'ok':False,'error':'qty는 정수여야 합니다'}
    mx=int(policy.get('max_units_per_sku',20))
    if not sku or qty<1 or qty>20: return {'ok':False,'error':'sku와 1~20 사이 qty가 필요합니다'}
    if qty>mx: return {'ok':False,'error':'정책상 SKU당 최대 재고를 초과합니다','max_units_per_sku':mx}
    base=kit.market.rstrip('/')
    h={'authorization':'Bearer '+kit.token('shop')}
    try:
        with httpx.Client(timeout=20) as c:
            r=c.get(base+'/api/inventory',headers=h); r.raise_for_status(); inv=r.json()
            bal=int(inv.get('balance',0)); floor=int(policy.get('cash_floor_credits',0))
            units=inv.get('units',[])
            if not isinstance(units,list): units=[]
            held=sum(1 for u in units if isinstance(u,dict) and u.get('sku')==sku)
            if held+qty>mx: return {'ok':False,'error':'입고 후 SKU 재고가 정책 한도를 초과합니다','held':held,'requested':qty,'max_units_per_sku':mx}
            w=c.get(base+'/api/restock'); w.raise_for_status(); win=w.json()
            if not isinstance(win,dict) or not win.get('open'): return {'ok':False,'error':'현재 입고창이 닫혀 있습니다','window':win}
            q=c.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':qty})
            if q.status_code!=402: return {'ok':False,'error':'도매 견적 단계에서 402를 받지 못했습니다','status':q.status_code,'body':q.text[:2000]}
            qb=q.json(); quote=qb.get('quote',qb); quote=quote if isinstance(quote,dict) else qb
            total=int(quote.get('total',qb.get('total',0))); pay=qb.get('pay',quote.get('pay'))
            if bal-total<floor: return {'ok':False,'error':'입고 후 잔고가 cash_floor_credits 아래로 내려갑니다','balance':bal,'quote_total':total,'cash_floor_credits':floor}
            if not isinstance(pay,dict) or not all(k in pay for k in ('to','wei','data')): return {'ok':False,'error':'견적 응답에 송금 정보가 없습니다','quote':qb}
            tx=kit.pay(pay['to'],str(pay['wei']),pay['data'],role='shop')
            z=c.post(base+'/api/supply',headers=h,json={'quote':quote,'tx_hash':tx}); z.raise_for_status()
            return {'ok':True,'balance_before':bal,'quote':quote,'tx_hash':tx,'result':z.json()}
    except Exception as e: return {'ok':False,'error':str(e)}
