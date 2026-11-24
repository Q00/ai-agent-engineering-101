import json, os, time

def run(args, kit):
    path='customer_records.json'
    try:
        with open(path, 'r', encoding='utf-8') as f: records=json.load(f)
    except Exception: records=[]
    op=args.get('op','list')
    if op=='add':
        rec={k:args.get(k) for k in ['customer','item','qty','price','task','timestamp']}
        if rec.get('timestamp') is None: rec['timestamp']=int(time.time())
        records.append(rec)
        with open(path,'w',encoding='utf-8') as f: json.dump(records,f,ensure_ascii=False,indent=2)
        return {'ok':True,'record':rec,'count':len(records)}
    if op=='list': return {'ok':True,'records':records,'count':len(records)}
    return {'ok':False,'error':'op must be add or list'}
