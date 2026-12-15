import httpx, time
SKU='G02f9f99c'
PRICE=14500
MIN_MARGIN=500
MIN_REMAINING=86400

def run(args, kit):
    base=kit.market.rstrip('/')
    headers={'authorization':'Bearer '+kit.token('shop')}
    with httpx.Client(timeout=20) as c:
        r=c.post(base+'/api/supply',headers=headers,json={'sku':SKU,'qty':1})
        try: body=r.json()
        except Exception: body={'text':r.text}
        if r.status_code!=402:
            return {'stage':'quote','status':r.status_code,'body':body,'purchased':False}
        quote=body.get('quote'); pay=body.get('pay'); units=body.get('units') or body.get('goods') or []
        try: total=int(body.get('total'))
        except (TypeError,ValueError): return {'stage':'quote','body':body,'purchased':False}
        expected_net=PRICE-(PRICE//100)-210
        if not quote or not isinstance(pay,dict) or total+MIN_MARGIN>expected_net:
            return {'stage':'economic_check','quote_total':total,'expected_net_sale_proceeds':expected_net,'required_margin':MIN_MARGIN,'purchased':False}
        if not isinstance(units,list) or not units:
            return {'stage':'shelf_life_check','quote_total':total,'error':'견적 단위 또는 유통기한을 확인할 수 없습니다.','purchased':False}
        expiries=[u.get('expires_at') for u in units if isinstance(u,dict) and u.get('expires_at') is not None]
        if len(expiries)!=len(units):
            return {'stage':'shelf_life_check','quote_total':total,'error':'모든 단위의 유통기한 확인이 필요합니다.','purchased':False}
        try:
            if min(float(x) for x in expiries)-time.time()<MIN_REMAINING:
                return {'stage':'shelf_life_check','quote_total':total,'purchased':False}
        except (TypeError,ValueError):
            return {'stage':'shelf_life_check','quote_total':total,'error':'유통기한을 확인할 수 없습니다.','purchased':False}
        tx=kit.pay(pay['to'],pay['wei'],pay['data'],role='shop')
        if isinstance(tx,dict): tx=tx.get('tx_hash') or tx.get('hash')
        if not tx: return {'stage':'payment','quote_total':total,'purchased':False}
        done=c.post(base+'/api/supply',headers=headers,json={'quote':quote,'tx_hash':tx})
        try: final=done.json()
        except Exception: final={'text':done.text}
        return {'stage':'confirmation','status':done.status_code,'quote_total':total,'tx_hash':tx,'body':final,'purchased':done.status_code==200}
