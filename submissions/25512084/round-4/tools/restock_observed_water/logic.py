import httpx

SKU='G00b8acf0'
PRICE=5400
MIN_MARGIN=500

def run(args,kit):
    base=kit.market.rstrip('/')
    headers={'authorization':'Bearer '+kit.token('shop')}
    with httpx.Client(timeout=20) as c:
        r=c.post(base+'/api/supply',headers=headers,json={'sku':SKU,'qty':1})
        try: body=r.json()
        except: body={'text':r.text}
        if r.status_code!=402:
            return {'stage':'quote','status':r.status_code,'body':body,'purchased':False}
        quote=body.get('quote'); total=body.get('total'); pay=body.get('pay')
        try: total=int(total)
        except: return {'stage':'quote','status':r.status_code,'body':body,'purchased':False}
        expected_net=PRICE-(PRICE//100)-210
        if not quote or not isinstance(pay,dict) or total+MIN_MARGIN>expected_net:
            return {'stage':'economic_check','quote_total':total,'expected_net_sale_proceeds':expected_net,'required_margin':MIN_MARGIN,'purchased':False}
        tx=kit.pay(pay['to'],pay['wei'],pay['data'],role='shop')
        if isinstance(tx,dict): tx=tx.get('tx_hash') or tx.get('hash')
        if not tx:
            return {'stage':'payment','quote_total':total,'error':'결제 도구가 거래 해시를 반환하지 않았습니다.','purchased':False}
        done=c.post(base+'/api/supply',headers=headers,json={'quote':quote,'tx_hash':tx})
        try: final=done.json()
        except: final={'text':done.text}
        return {'stage':'confirmation','status':done.status_code,'quote_total':total,'tx_hash':tx,'body':final,'purchased':done.status_code==200}
