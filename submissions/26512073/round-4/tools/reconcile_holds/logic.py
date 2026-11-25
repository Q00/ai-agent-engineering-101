import json,time,os,hashlib

STATE='business_holds_v2.json'; REC='business_reconciliation_v2.json'
def load(path,key):
    if not os.path.exists(path): return {'version':2,key:[]}
    with open(path,encoding='utf-8') as f: x=json.load(f)
    if not isinstance(x,dict) or x.get('version')!=2 or not isinstance(x.get(key),list): raise RuntimeError('corrupt_business_state')
    return x
def save(path,x):
    with open(path,'w',encoding='utf-8') as f: json.dump(x,f,ensure_ascii=False,sort_keys=True,indent=2)
def exact(e,k,v): return isinstance(e,dict) and e.get('data',{}).get(k)==v
def run(args,kit):
    a=args.get('action','get'); h=load(STATE,'holds'); r=load(REC,'records')
    if a=='record':
        q=args.get('hold');
        if not isinstance(q,dict) or not q.get('unit') or not q.get('checkout_hash'): return {'error':'invalid_hold'}
        q=dict(q); q.setdefault('hold_id',hashlib.sha256(json.dumps(q,sort_keys=True).encode()).hexdigest()[:24]); q.setdefault('status','issued'); q.setdefault('created_at',int(time.time()))
        h['holds']=[z for z in h['holds'] if z.get('hold_id')!=q['hold_id']]; h['holds'].append(q); save(STATE,h); return {'ok':True,'hold':q}
    if a=='get': return h
    if a!='reconcile': return {'error':'unknown_action'}
    unit=args.get('unit'); ch=args.get('checkout_hash'); tx=args.get('tx_hash'); es=args.get('ledger_entries'); complete=args.get('complete_coverage',False)
    if not unit or not ch or not isinstance(es,list): return {'error':'insufficient_scope'}
    relevant=[]
    for e in es:
        if not isinstance(e,dict) or not isinstance(e.get('data'),dict): continue
        d=e['data']
        if d.get('unit')==unit or d.get('checkout_hash')==ch or (tx and d.get('tx_hash')==tx): relevant.append(e)
    if not complete: status='unresolved'
    else:
        pays=[e for e in relevant if e.get('kind')=='transfer' and e['data'].get('unit')==unit and e['data'].get('checkout_hash')==ch and (not tx or e['data'].get('tx_hash')==tx)]
        settles=[e for e in relevant if e.get('kind')=='settle' and e['data'].get('unit')==unit and e['data'].get('checkout_hash')==ch and (not tx or e['data'].get('tx_hash')==tx)]
        status='settled' if settles else ('paid_unsettled' if pays else 'unmatched')
    item={'unit':unit,'checkout_hash':ch,'tx_hash':tx,'status':status,'coverage_complete':bool(complete),'checked_at':int(time.time()),'matched_seq':[e.get('seq') for e in relevant]}
    r['records']=[z for z in r['records'] if not (z.get('unit')==unit and z.get('checkout_hash')==ch)]; r['records'].append(item); save(REC,r); return item
