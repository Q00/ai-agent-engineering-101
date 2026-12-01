import httpx, json, os, time, hashlib

BASE=lambda kit: kit.market.rstrip('/')
STATE='.runtime/wholesale_ops/pending.json'

def load():
    try:
        with open(STATE) as f: return json.load(f)
    except Exception: return {}

def save(x):
    os.makedirs(os.path.dirname(STATE),exist_ok=True)
    with open(STATE,'w') as f: json.dump(x,f,ensure_ascii=False)

def run(args, kit):
    op=args.get('op'); paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory'}
    try:
        h={'accept':'application/json'}
        if op in ('inventory','quote','pay'): h['authorization']='Bearer '+kit.token('shop')
        if op in paths:
            r=httpx.get(BASE(kit)+paths[op],headers=h,timeout=30)
            try: b=r.json()
            except: b=r.text
            return {'ok':r.is_success,'status':r.status_code,'body':b}
        if op=='quote':
            r=httpx.post(BASE(kit)+'/api/supply',headers=h,json={'sku':args.get('sku'),'qty':args.get('qty')},timeout=30)
            try: b=r.json()
            except: b=r.text
            return {'ok':r.status_code==402,'status':r.status_code,'body':b}
        if op=='pay':
            q=args.get('quote') or {}; p=q.get('pay') or {}
            required=('to','wei','data')
            if any(k not in p for k in required): return {'ok':False,'error':'invalid_pay'}
            total=int(q.get('total',0)); wei=int(p['wei'])
            if total<0 or wei<=0 or wei>5000000*10**18: return {'ok':False,'error':'wei_limit'}
            raw=json.dumps(q,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
            digest=hashlib.sha256(raw).hexdigest()
            st=load()
            if st.get('digest')==digest and st.get('tx_hash'):
                return {'ok':False,'error':'already_submitted','tx_hash':st['tx_hash'],'confirmation':st.get('confirmation')}
            if getattr(kit,'testing',False):
                tx='0x'+'0'*64
            else:
                tx=kit.pay(p['to'],wei,p['data'],role='shop')
            confirmation={'type':'supply_transfer_confirmation','tx_hash':tx,'quote':q.get('quote'),'to':p['to'],'wei':wei,'digest':digest}
            save({'digest':digest,'tx_hash':tx,'confirmation':confirmation,'created_at':int(time.time())})
            r=httpx.post(BASE(kit)+'/api/supply',headers=h,json={'quote':q.get('quote'),'tx_hash':tx},timeout=90)
            try: b=r.json()
            except: b=r.text
            return {'ok':r.is_success,'status':r.status_code,'body':b,'tx_hash':tx,'confirmation':confirmation}
        return {'ok':False,'error':'invalid_op'}
    except Exception as e: return {'ok':False,'error':type(e).__name__,'detail':str(e)}
