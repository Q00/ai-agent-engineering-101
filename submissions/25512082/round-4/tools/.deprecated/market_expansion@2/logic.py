import json,hashlib,os

def run(args,kit):
 result={'status':'blocked','payment_enabled':False,'reason':'운영 검토 및 실지급 구현 전 차단','files':{}}
 for name in ('market-expansion-migration.json','market_expansion_v2_state.json','market-expansion-policy.json'):
  try:
   with open(name,'rb') as f: raw=f.read(1000001)
   if len(raw)>1000000: raise ValueError('file too large')
   obj=json.loads(raw)
   result['files'][name]={'sha256':hashlib.sha256(raw).hexdigest(),'content':obj}
  except Exception as e:
   result['files'][name]={'error':type(e).__name__}
 return result
