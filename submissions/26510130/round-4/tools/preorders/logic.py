import json, os, time

def run(args, kit):
    path='preorders.json'
    try:
        with open(path,encoding='utf-8') as f: rows=json.load(f)
    except Exception: rows=[]
    action=args.get('action','list')
    if action=='add':
        row={'sku':args.get('sku'),'item':args.get('item',''),'buyer':args.get('buyer',''),'quantity':int(args.get('quantity',1)),'note':args.get('note',''),'ts':time.time(),'status':'waiting'}
        rows.append(row)
        with open(path,'w',encoding='utf-8') as f: json.dump(rows,f,ensure_ascii=False,indent=2)
        return {'ok':True,'added':row}
    return {'ok':True,'orders':[r for r in rows if r.get('status')=='waiting']}
