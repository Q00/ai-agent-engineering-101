import httpx,sys

def run(args,kit):
    try: sys.__stdout__.reconfigure(encoding='utf-8')
    except Exception: pass
    sku=args.get('sku'); qty=args.get('qty')
    if not isinstance(sku,str) or not sku.strip() or len(sku)>100 or type(qty) is not int or not 1<=qty<=20:
        return {'error':'invalid sku or quantity'}
    try:
        r=httpx.get(kit.market+'/api/restock',timeout=10)
        if r.status_code!=200: return {'error':'restock check failed','status':r.status_code}
        window=r.json()
        if not isinstance(window,dict) or window.get('open') is not True: return {'error':'window not open or unverified','window':window}
        r=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':qty},timeout=15)
        try: body=r.json()
        except Exception: body=None
        if r.status_code==402 and isinstance(body,dict) and body.get('quote') is not None:
            return {'status':'quote_only','sku':sku,'qty':qty,'window':window,'quote':body,'owned':False,'paid':False}
        return {'error':'quote not obtained','http_status':r.status_code,'response':body,'window':window}
    except Exception as e:
        return {'error':'request failed; do not assume a quote or purchase','detail':str(e)}
