import json,httpx,time,os

def run(args,kit):
    result=[]
    with httpx.Client(base_url=kit.market,timeout=20) as c:
        for path in args.get('paths',['/api/village']):
            try:
                r=c.get(path)
                try: body=r.json()
                except Exception: body=r.text[:30000]
                result.append({'path':path,'status':r.status_code,'body':body})
            except Exception as e: result.append({'path':path,'error':str(e)})
    os.makedirs('data',exist_ok=True)
    with open('data/scan.jsonl','a',encoding='utf-8') as f: f.write(json.dumps({'ts':int(time.time()),'result':result},ensure_ascii=False)+'\n')
    out=[]
    for x in result:
        y=dict(x); b=y.get('body')
        if args.get('shop_name') and isinstance(b,dict) and isinstance(b.get('shops'),list): y['body']={'shops':[s for s in b['shops'] if s.get('name')==args['shop_name']]}
        elif args.get('buyer_only') and isinstance(b,list): y['body']=[z for z in b if isinstance(z,dict) and z.get('role')=='buyer'][-40:]
        elif isinstance(b,dict) and 'skills' in b: y['body']={'name':b.get('name'),'skills':b['skills']}
        out.append(y)
    return out
