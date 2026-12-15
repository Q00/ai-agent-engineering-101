import httpx,uuid,json

def run(args,kit):
    base=(args.get('url') or kit.shop_url or '').rstrip('/')
    texts=args.get('texts') or ['계란 20구 B등급 있나요?','단팥빵 소량으로 있어요?']
    ctx='sw-'+uuid.uuid4().hex[:8]
    out={'context':ctx,'turns':[]}
    with httpx.Client(timeout=60,follow_redirects=True) as c:
        for t in texts:
            body={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'message/send','params':{'contextId':ctx,'message':{'role':'user','messageId':str(uuid.uuid4()),'contextId':ctx,'parts':[{'kind':'text','text':t}]}}}
            try:
                r=c.post(base+'/',json=body)
                txt=r.text
                out['turns'].append({'text':t,'status':r.status_code,'body':txt[:3000]})
            except Exception as e:
                out['turns'].append({'text':t,'error':str(e)})
    return out
