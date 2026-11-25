import json,time,hashlib

def load(path, key):
    try:
        with open(path,'r',encoding='utf-8') as f: x=json.load(f)
    except Exception: x={}
    if not isinstance(x,dict): x={}
    if not isinstance(x.get(key),list): x[key]=[]
    x.setdefault('version',1)
    return x

def save(path,x):
    with open(path,'w',encoding='utf-8') as f: json.dump(x,f,ensure_ascii=False,sort_keys=True,indent=2)

def run(args,kit):
    action=args.get('action','get')
    hdb=load('holds.json','holds'); rdb=load('reconciliation.json','records')
    if action=='record':
        h=dict(args.get('hold') or {})
        h.setdefault('hold_id',hashlib.sha256(json.dumps(h,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:24])
        h.setdefault('status','issued'); h.setdefault('created_at',int(time.time()))
        hdb['holds']=[x for x in hdb['holds'] if isinstance(x,dict) and x.get('hold_id')!=h['hold_id']]
        hdb['holds'].append(h); save('holds.json',hdb); return {'ok':True,'hold':h}
    if action=='get': return hdb
    if action=='reconcile':
        unit=args.get('unit'); ch=args.get('checkout_hash'); tx=args.get('tx_hash'); entries=args.get('ledger_entries') or []
        matches=[]
        for e in entries:
            s=json.dumps(e,ensure_ascii=False,sort_keys=True).lower()
            if any(v and str(v).lower() in s for v in (unit,ch,tx)): matches.append(e)
        payment=any(str(e.get('kind','')).lower() in ('payment','transfer','shop_payment') or (tx and tx.lower() in json.dumps(e,sort_keys=True).lower()) for e in matches)
        settlement=any(str(e.get('kind','')).lower() in ('settlement','clearing','sale_settlement') for e in matches)
        status='settled' if settlement else ('paid_unsettled' if payment else 'unmatched')
        item={'unit':unit,'checkout_hash':ch,'tx_hash':tx,'status':status,'matches':matches,'checked_at':int(time.time())}
        rdb['records']=[x for x in rdb['records'] if not (isinstance(x,dict) and x.get('unit')==unit and x.get('checkout_hash')==ch)]
        rdb['records'].append(item); save('reconciliation.json',rdb); return item
    return {'error':'unknown action'}
