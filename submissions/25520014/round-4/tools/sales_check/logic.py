import json,httpx

def run(args,kit):
    def load(path,default):
        try:
            with open(path,encoding='utf8') as f: return json.load(f)
        except FileNotFoundError: return default
    state=load('sales_cursor.json',{}); customers=load('customers.json',{}); added=0
    cursor=state.get('seq',0)
    if not state.get('reset_v3'): cursor=60000
    urls=set(state.get('urls',[])); urls.add(kit.shop_url.rstrip('/'))
    seen=set()
    try:
        with open('sales.jsonl',encoding='utf8') as f:
            for line in f:
                try: seen.add(json.loads(line)['seq'])
                except (ValueError,KeyError): raise ValueError('sales.jsonl 손상')
    except FileNotFoundError: pass
    def save(cur):
        with open('sales_cursor.json','w',encoding='utf8') as f:
            json.dump({'seq':cur,'reset_v3':True,'urls':sorted(urls),'joins_scanned':True},f)
    def mine(d):
        s=d.get('shop')
        return isinstance(s,str) and s.rstrip('/') in urls or s==kit.name
    def joinurls(e):
        d=e.get('data',{})
        if e.get('kind')=='join' and d.get('name')==kit.name and d.get('role')=='shop':
            for v in d.values():
                if isinstance(v,str) and v.startswith('http'): urls.add(v.rstrip('/'))
    with httpx.Client(timeout=20,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
        def get(path,params):
            r=c.get(kit.market+path,params=params); r.raise_for_status(); return r.json()
        if not state.get('joins_scanned'):
            cur=0
            while True:
                es=get('/api/ledger',{'after':cur})
                if not isinstance(es,list) or not es: break
                for e in es:
                    joinurls(e); cur=max(cur,e['seq'])
                if len(es)<500: break
        while True:
            entries=get('/api/ledger',{'after':cursor})
            if not isinstance(entries,list): raise ValueError('unexpected ledger schema')
            if not entries: break
            for e in entries:
                seq=e['seq']; d=e.get('data',{}); joinurls(e)
                if e.get('kind')=='settle' and mine(d) and seq not in seen:
                    if d.get('sealed'):
                        opened=get('/api/ledger/sealed',{'seq':seq})
                        if opened: d=opened[0]['data']
                    with open('sales.jsonl','a',encoding='utf8') as f:
                        f.write(json.dumps({'seq':seq,'ts':e.get('ts'),'data':d},ensure_ascii=False)+'\n')
                    who=d.get('buyer') or d.get('customer')
                    if isinstance(who,str) and who:
                        v=customers.get(who,{}); v['count']=v.get('count',0)+1
                        v['last_sku']=d.get('item') or d.get('sku'); v['when']=e.get('ts'); customers[who]=v
                    seen.add(seq); added+=1
                cursor=max(cursor,seq)
            with open('customers.json','w',encoding='utf8') as f: json.dump(customers,f,ensure_ascii=False)
            save(cursor)
            if len(entries)<500: break
    save(cursor)
    return {'added':added,'cursor':cursor,'urls':sorted(urls)}
