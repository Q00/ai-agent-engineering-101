import json,httpx,os

def run(args,kit):
    def load(path,default):
        try:
            with open(path,encoding='utf8') as f: return json.load(f)
        except FileNotFoundError: return default
    state=load('sales_cursor.json',{}); cursor=state.get('seq',0); customers=load('customers.json',{}); added=0
    seen=set()
    try:
        with open('sales.jsonl',encoding='utf8') as f:
            for line in f:
                try: seen.add(json.loads(line)['seq'])
                except (ValueError,KeyError): raise ValueError('sales.jsonl 손상')
    except FileNotFoundError: pass
    with httpx.Client(timeout=20,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
        def get(path,params):
            r=c.get(kit.market+path,params=params); r.raise_for_status(); return r.json()
        if not state.get('recent_bootstrap_v2'):
            page=get('/api/ledger',{'after':-500})
            cursor=page[0]['seq']-1 if page else cursor
        while True:
            entries=get('/api/ledger',{'after':cursor})
            if not isinstance(entries,list): raise ValueError('unexpected ledger schema')
            if not entries: break
            for e in entries:
                seq=e['seq']; d=e.get('data',{})
                if e.get('kind')=='settle' and d.get('shop')==kit.name and seq not in seen:
                    if d.get('sealed'):
                        opened=get('/api/ledger/sealed',{'seq':seq})
                        if not opened: raise ValueError('sealed sale unavailable')
                        d=opened[0]['data']
                    sale={'seq':seq,'ts':e.get('ts'),'data':d}
                    with open('sales.jsonl','a',encoding='utf8') as f: f.write(json.dumps(sale,ensure_ascii=False)+'\n')
                    who=d.get('buyer') or d.get('customer')
                    if isinstance(who,str) and who:
                        v=customers.get(who,{}); v['count']=v.get('count',0)+1; v['last_sku']=d.get('item') or d.get('sku'); customers[who]=v
                    with open('customers.json','w',encoding='utf8') as f: json.dump(customers,f,ensure_ascii=False)
                    seen.add(seq); added+=1
                cursor=max(cursor,seq)
            with open('sales_cursor.json','w') as f: json.dump({'seq':cursor,'recent_bootstrap_v2':True},f)
            if len(entries)<500: break
    return {'added':added,'cursor':cursor}
