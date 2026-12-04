import httpx,uuid,sys

def run(args,kit):
    try: sys.__stdout__.reconfigure(encoding='utf-8')
    except Exception: pass
    payload={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'SendMessage','params':{'message':{'messageId':str(uuid.uuid4()),'role':'ROLE_USER','parts':[{'text':'G0011e806 1개 재고를 확인해 주세요.'}],'metadata':{'from':'Raksmey A2A Shop 자체 진단'}}}}
    try:
        r=httpx.post(kit.shop_url,json=payload,headers={'A2A-Version':'1.0'},timeout=20)
        return {'status':r.status_code,'response':r.json()}
    except Exception as e: return {'error':str(e)}
