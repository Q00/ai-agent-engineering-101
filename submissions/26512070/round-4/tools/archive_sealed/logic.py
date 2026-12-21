import os,json,hashlib,httpx

def run(args,kit):
 os.makedirs('data/sealed',exist_ok=True);rows=args.get('_rows',[]) if kit.testing else []
 if not kit.testing and os.path.exists('data/ledger.jsonl'):
  with open('data/ledger.jsonl',encoding='utf-8') as f:
   for line in f:
    try: rows.append(json.loads(line))
    except ValueError: pass
 out=[]
 for row in rows:
  d=row.get('data',{});seq=row.get('seq');shop=str(d.get('shop','')).rstrip('/')
  if row.get('kind')!='settle' or not d.get('sealed') or shop not in (kit.shop_url.rstrip('/'),kit.name):continue
  dest='data/sealed/seq-'+str(int(seq))+'.json'
  if os.path.exists(dest):out.append({'seq':seq,'status':'saved'});continue
  try:
   if kit.testing:status,body=200,args['_response']
   else:
    r=httpx.get(kit.market+'/api/ledger/sealed',params={'seq':seq},headers={'authorization':'Bearer '+kit.token('shop')},timeout=10);status=r.status_code;body=r.json()
   if status!=200:out.append({'seq':seq,'status':'retry','http':status});continue
   if isinstance(body,list) and len(body)==1 and isinstance(body[0],dict):body=body[0]
   if not isinstance(body,dict):out.append({'seq':seq,'status':'unexpected_shape','type':type(body).__name__,'length':len(body) if isinstance(body,(list,str)) else None,'first_keys':list(body[0]) if isinstance(body,list) and body and isinstance(body[0],dict) else None});continue
   salt=body.get('salt');data=body.get('data')
   if not isinstance(salt,str) or not isinstance(data,dict):out.append({'seq':seq,'status':'unexpected_shape','keys':list(body)});continue
   if hashlib.sha256(salt.encode()+kit.canon(data)).hexdigest()!=d['sealed']:out.append({'seq':seq,'status':'commitment_mismatch','keys':list(body)});continue
   tmp=dest+'.tmp'
   with open(tmp,'w',encoding='utf-8') as f:json.dump({'public':row,'response':body},f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
   os.replace(tmp,dest);out.append({'seq':seq,'status':'archived'})
  except Exception as e:out.append({'seq':seq,'status':'retry','error':type(e).__name__})
 return {'orders':out}
