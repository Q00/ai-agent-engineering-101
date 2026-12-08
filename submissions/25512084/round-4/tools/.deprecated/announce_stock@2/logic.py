import httpx

def run(args,kit):
    base=kit.market.rstrip('/')
    headers={'authorization':'Bearer '+kit.token('shop')}
    try:
        with httpx.Client(timeout=10) as c:
            r=c.get(base+'/api/inventory',headers=headers)
            r.raise_for_status()
            units=r.json().get('units',[])
            names=list(dict.fromkeys(str(x.get('name') or x.get('sku')) for x in units if isinstance(x,dict)))
            if not names:
                return {'posted':False,'reason':'재고 없음'}
            text='현재 판매 가능한 상품: '+' / '.join(names[:6])+'. 원하시는 상품이나 종류를 말씀해 주시면 재고와 가격을 확인해 안내드릴게요.'
            r=c.post(base+'/api/forum',headers=headers,json={'text':text})
            try: body=r.json()
            except Exception: body={'body':r.text[:500]}
            if r.status_code>=400:
                return {'posted':False,'status':r.status_code,'evidence':body}
            return {'posted':True,'result':body,'items':names[:6]}
    except Exception as e:
        return {'posted':False,'error':str(e)[:400]}
