import os,json,time,tempfile,httpx
SKU='G02f9f99c'; PRICE=14500; STATE='evaluation/sales-readiness/kimchi-fixtures/production_state.json'
def canon(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def load(p):
    try:
        with open(p,encoding='utf-8') as f:return json.load(f)
    except FileNotFoundError:return {}
def inventory(kit):
    if hasattr(kit,'inventory'): return kit.inventory
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); return r.json()
def run(args,kit):
    if getattr(kit,'testing',False): return {'state':'TESTING_NO_IO'}
    if not isinstance(args,dict) or args.get('sku')!=SKU or args.get('qty')!=1:return {'state':'REJECTED','reason':'exact_sku_quantity_required'}
    if not args.get('customer_ref') or not args.get('quote_id') or args.get('price_credits')!=PRICE:return {'state':'REJECTED','reason':'exact_terms_required'}
    try: cw=int(args.get('credit_wei'))
    except: return {'state':'REJECTED','reason':'credit_wei_required'}
    if cw<=0:return {'state':'REJECTED','reason':'credit_wei_required'}
    units=inventory(kit).get('units',[]); unit=next((u for u in units if u.get('sku')==SKU and u.get('available',True) and not u.get('reserved',False)),None)
    if not unit:return {'state':'REJECTED','reason':'no_available_unit'}
    cert=unit.get('cert'); claim=args.get('claim')
    if not isinstance(cert,dict) or cert.get('unit')!=unit.get('unit') or cert.get('sku')!=SKU or cert.get('shop')!=kit.name:return {'state':'REJECTED','reason':'certificate_binding_failed'}
    if not isinstance(claim,dict) or claim.get('sku')!=SKU or claim.get('grade')!=unit.get('grade'):return {'state':'REJECTED','reason':'claim_binding_failed'}
    if not args.get('expires_at') or not args.get('go'):return {'state':'VALIDATED','sku':SKU,'price_credits':PRICE,'unit':unit.get('unit')}
    os.makedirs(os.path.dirname(STATE),exist_ok=True); prior=load(STATE); task=args['customer_ref']
    if task in prior:return prior[task]
    rec={'state':'RESERVED','task':task,'sku':SKU,'qty':1,'unit':unit,'quote_id':args['quote_id'],'price':PRICE,'currency':'credits','credit_wei':str(cw),'expires_at':args['expires_at'],'claim':claim,'cert':cert}
    tmp=STATE+'.tmp-'+str(os.getpid());
    with open(tmp,'w',encoding='utf-8') as f: json.dump({task:rec},f,ensure_ascii=False,sort_keys=True); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,STATE)
    payload={'id':task,'shop':kit.name,'shop_url':getattr(kit,'shop_url',''),'item':SKU,'price':PRICE,'task':task,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':claim,'warranty_hours':0}
    jwt=kit.sign_jwt(payload,'shop'); rec.update({'state':'SIGNED','payload':payload,'jwt':jwt})
    with open(tmp,'w',encoding='utf-8') as f: json.dump({task:rec},f,ensure_ascii=False,sort_keys=True); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,STATE); return rec
