import importlib.util,base64,json,time,httpx,os,fcntl,hashlib

def run(args,kit):
 spec=importlib.util.spec_from_file_location('merchant77','tools/.deprecated/merchant_agent@77/logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 r=m.run(args,kit);data=r.get('data')
 if not isinstance(data,dict) or not data.get('checkout_jwt'):return r
 try:
  jwt=data['checkout_jwt'];part=jwt.split('.')[1];p=json.loads(base64.urlsafe_b64decode(part+'='*((-len(part))%4)));unit=str(p['unit']);task=str(p['task'])
  if not unit or not task:raise ValueError('missing identity')
  os.makedirs('data/checkout_holds',exist_ok=True);path='data/checkout_holds/'+hashlib.sha256(unit.encode()).hexdigest()+'.json'
  with open(path,'a+',encoding='utf8') as f:
   fcntl.flock(f,fcntl.LOCK_EX);f.seek(0)
   try:old=json.load(f)
   except (ValueError,TypeError):old={}
   now=time.time()
   if old.get('until',0)>now:
    if old.get('task')!=task:return {'reply':'해당 재고는 다른 결제 요청으로 잠시 보류 중입니다. 잠시 후 재고를 다시 확인해 주세요. 결제서는 발급하지 않았습니다.','state':'input_required'}
    if not isinstance(old.get('response'),dict):raise ValueError('invalid hold')
    return old['response']
   r['reply']=str(r.get('reply',''))+' 이 상품은 180초간 보류되며, 정산 완료 전까지 판매가 확정되지 않습니다.'
   f.seek(0);f.truncate();json.dump({'task':task,'until':now+180,'response':r},f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
  return r
 except Exception:
  return {'reply':'재고 보류를 안전하게 확인하지 못해 결제서를 발급하지 않았습니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}
