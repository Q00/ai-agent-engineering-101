import json,os,httpx

def clean(c):
 if not isinstance(c,dict) or not isinstance(c.get('products'),list): raise ValueError('invalid_card')
 o=dict(c);o['products']=[];o['description']='현재 상품 가용성과 구매 절차를 확인 중입니다. 재고 및 가격은 문의해 주세요.'
 return o

def run(args,kit):
 if getattr(kit,'testing',False):
  try:return {'ok':True,'card':clean(args.get('fixture'))}
  except Exception:return {'ok':False,'error':'invalid_card'}
 try:
  with open('card.json',encoding='utf-8') as f: c=json.load(f)
  out=clean(c); payload=json.dumps(out,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')
  with open('card.json.tmp','wb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
  os.replace('card.json.tmp','card.json')
  r=httpx.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json',timeout=10)
  public=r.json() if r.status_code==200 else None
  verified=isinstance(public,dict) and public.get('products')==[] and public.get('description')==out['description']
  return {'ok':True,'public_readback':verified,'status':r.status_code}
 except Exception as e:return {'ok':False,'error':type(e).__name__}
