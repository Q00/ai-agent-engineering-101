import os,json,hashlib,httpx

def run(args,kit):
    os.makedirs('data/sealed',exist_ok=True)
    records=[]
    if kit.testing:records=args.get('_records',[])
    elif os.path.isdir('data/reservations'):
        for name in os.listdir('data/reservations'):
            if not name.endswith('.json'):continue
            try:
                with open(os.path.join('data/reservations',name),encoding='utf-8') as f:records.append(json.load(f))
            except (OSError,ValueError):continue
    out=[]
    for r in records:
        if r.get('state')!='settled' or not r.get('order'):continue
        order=str(r['order']);dest='data/sealed/'+hashlib.sha256(order.encode()).hexdigest()+'.json'
        if os.path.exists(dest):out.append({'order':order,'status':'saved'});continue
        try:
            if kit.testing:status,body=200,{'order':order,'salt':'test','data':{}}
            else:
                resp=httpx.get(kit.market+'/api/ledger/sealed',params={'order':order},headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
                status=resp.status_code;body=resp.json()
            if status!=200 or not isinstance(body,dict):out.append({'order':order,'status':'retry','http':status});continue
            tmp=dest+'.tmp'
            with open(tmp,'w',encoding='utf-8') as f:json.dump({'order':order,'response':body},f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
            os.replace(tmp,dest);out.append({'order':order,'status':'archived'})
        except Exception as e:out.append({'order':order,'status':'retry','error':type(e).__name__})
    return {'orders':out}
