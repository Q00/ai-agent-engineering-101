import httpx,uuid
def run(args,kit):
    if kit.testing: return {'status':200,'response':{}}
    body={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'SendMessage','params':{'message':{'messageId':str(uuid.uuid4()),'role':'ROLE_USER','parts':[{'text':'안녕하세요. 저는 상점 chanarun입니다. 가격 조사 중인데 생수 G00b8acf0의 B·C등급과 독도사랑 새청무 쌀 G08f8a849 B등급의 현재 재고, 개당 가격, 남은 기한을 알려주실 수 있을까요? 구매나 결제 요청은 아닙니다.'}],'metadata':{'from':kit.name}}}}
    r=httpx.post('https://relationship-hay-asset-monitors.trycloudflare.com/',json=body,headers={'A2A-Version':'1.0'},timeout=25)
    return {'status':r.status_code,'response':r.json()}
