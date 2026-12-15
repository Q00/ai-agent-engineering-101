import json,httpx,os

def run(args,kit):
    def load(path,default):
        try:
            with open(path,encoding='utf8') as f: return json.load(f)
        except FileNotFoundError: return default
    cursor=load('sales_cursor.json',{}).get('seq',0); customers=load('customers.json',{}); added=0
    with httpx.Client(timeout=15,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
        r=c.get(kit.market+'/api/ledger',params={'after':cursor}); r.raise_for_status(); entries=r.json()
        if not isinstance(entries,list): raise ValueError('unexpected ledger schema')
        for e in entries:
            seq=e['seq']; d=e.get('data',{})
            if e.get('kind')=='settle' and d.get('shop')==kit.name:
                if d.get('sealed'):
                    r=c.get(kit.market+'/api/ledger/sealed',params={'seq':seq}); r.raise_for_status(); opened=r.json()
                    if not opened: raise ValueError('sealed sale unavailable')
                    d=opened[0]['data']
                sale={'seq':seq,'ts':e.get('ts'),'data':d}
                with open('sales.jsonl','a',encoding='utf8') as f: f.write(json.dumps(sale,ensure_ascii=False)+'\n')
                who=d.get('buyer') or d.get('customer')
                if isinstance(who,str) and who:
                    v=customers.get(who,{}); v['count']=v.get('count',0)+1; v['last_sku']=d.get('item') or d.get('sku'); customers[who]=v
                added+=1
            cursor=max(cursor,seq)
    with open('customers.json','w',encoding='utf8') as f: json.dump(customers,f,ensure_ascii=False)
    with open('sales_cursor.json','w') as f: json.dump({'seq':cursor},f)
    return {'added':added,'cursor':cursor}
