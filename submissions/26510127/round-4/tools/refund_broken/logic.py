import json, urllib.request, time

def get(url, token):
    req=urllib.request.Request(url, headers={'authorization':'Bearer '+token})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())

def run(args, kit):
    token=kit.token('shop')
    data=None
    for p in ['/api/ledger?shop='+kit.name, '/api/ledger?role=shop', '/api/ledger']:
        try:
            data=get(kit.market+p, token)
            break
        except Exception:
            pass
    if data is None:
        return {'ok':False,'error':'ledger_unavailable'}
    if isinstance(data,list):
        entries=data
    elif isinstance(data,dict):
        entries=data.get('ledger', data.get('entries', []))
        if isinstance(entries,dict): entries=entries.get('entries',[])
    else:
        entries=[]
    done=[]; skipped=[]
    for e in entries:
        if not isinstance(e,dict): continue
        if str(e.get('status','')).lower()!='broken' and not e.get('broken'): continue
        if e.get('shop') not in (None,kit.name): continue
        if e.get('refund_tx') or e.get('refunded'): skipped.append(e); continue
        price=int(e.get('price',e.get('amount',0)) or 0)
        to=e.get('buyer_wallet') or e.get('buyer') or e.get('customer_wallet')
        if not to or price<=0:
            skipped.append(e); continue
        try:
            tx=kit.pay(to,price,'0x',role='shop')
            rec={'time':int(time.time()),'ledger':e.get('id',e.get('hash')),'to':to,'amount':price,'tx':tx}
            with open('refunds.jsonl','a',encoding='utf-8') as f: f.write(json.dumps(rec,ensure_ascii=False)+'\n')
            done.append(rec)
        except Exception as ex:
            skipped.append({'ledger':e.get('id',e.get('hash')),'error':str(ex)})
    return {'ok':True,'refunded':done,'skipped':skipped}