import httpx,uuid,json

def run(args,kit):
 cases=[('text',[{'text':'G0011e806 1개 재고를 확인해 주세요.'}]),('data',[{'data':{'sku':'G0011e806','quantity':1}}]),('mixed',[{'text':'재고를 확인해 주세요.'},{'data':{'sku':'G0011e806','quantity':1}}])]
 out=[]
 for name,parts in cases:
  payload={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'SendMessage','params':{'message':{'messageId':str(uuid.uuid4()),'role':'ROLE_USER','parts':parts,'metadata':{'from':'Raksmey A2A Shop 자체 진단'}}}}
  try:
   r=httpx.post(kit.shop_url,json=payload,headers={'A2A-Version':'1.0'},timeout=15)
   try: body=r.json()
   except Exception: body={'error':'non-JSON response'}
   out.append({'case':name,'status':r.status_code,'response':body})
  except Exception as e:out.append({'case':name,'error':str(e)})
 return {'result_json':json.dumps({'cases':out,'notice':'Transport diagnostics only; inspect returned data against authenticated inventory.'},ensure_ascii=True)}
