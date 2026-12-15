import os,json,hashlib,base64,time,httpx
P='evaluation/recurring-trade-100'
ALLOWED={'Ge21123c','Gfb75cab6','Ge7c7a1f6'}
def rawpath(sku): return P+'/facts/'+sku+'.quote.json'
def readj(p):
    with open(p,'rb') as f:return json.loads(f.read())
def run(args,kit):
    mode=args.get('mode'); sku=args.get('sku'); qty=args.get('qty')
    if mode not in ('quote','execute') or sku not in ALLOWED or qty!=1:return {'status':'blocked','reason':'invalid_arguments'}
    os.makedirs(P+'/facts',exist_ok=True)
    if mode=='quote':
        if kit.testing:return {'status':'blocked','reason':'testing_no_quote'}
        r=httpx.post(kit.market+'/api/supply',json={'sku':sku,'qty':1},headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
        if r.status_code!=402:return {'status':'blocked','reason':'quote_requires_402','http_status':r.status_code}
        raw=r.content; h=hashlib.sha256(raw).hexdigest()
        try:q=json.loads(raw)
        except Exception:return {'status':'blocked','reason':'invalid_quote_json'}
        if not isinstance(q,dict) or not isinstance(q.get('quote'),dict):return {'status':'blocked','reason':'missing_quote'}
        meta={'schema':'restock-quote-raw-v1','sku':sku,'captured_at':int(time.time()),'sha256':h,'raw_b64':base64.b64encode(raw).decode()}
        t=rawpath(sku)+'.tmp';open(t,'w').write(json.dumps(meta,separators=(',',':')));os.replace(t,rawpath(sku))
        return {'status':'quoted','sku':sku,'sha256':h,'quote_id':q['quote'].get('id',q.get('quote_id'))}
    if not args.get('go') or args.get('mandate_id')!='owner-recurrent-restock-100-v1' or args.get('max_tokrw')!=100:return {'status':'blocked','reason':'mandate_or_go'}
    try:m=readj(rawpath(sku)); raw=base64.b64decode(m['raw_b64']);
    except Exception:return {'status':'blocked','reason':'missing_raw_quote'}
    if hashlib.sha256(raw).hexdigest()!=m.get('sha256') or args.get('demand_proof_sha256')!=m.get('sha256'):return {'status':'blocked','reason':'raw_integrity'}
    try:q=json.loads(raw); q=q['quote']; units=q['units']; pay=q['pay']; total=q['total'];
    except Exception:return {'status':'blocked','reason':'quote_schema'}
    if q.get('sku',sku)!=sku or len(units)!=1 or total!=q.get('goods',0)+q.get('storage',0)+q.get('fees',0)+q.get('forum_fees',0):return {'status':'blocked','reason':'quote_mismatch'}
    if total>10000 or not isinstance(pay.get('to'),str) or not isinstance(pay.get('data'),str):return {'status':'blocked','reason':'limit_or_pay_schema'}
    try:chain=httpx.get(kit.market+'/api/chain',timeout=20).json(); cw=int(chain['credit_wei']); wei=str(int(total)*cw)
    except Exception:return {'status':'blocked','reason':'credit_scale_unavailable'}
    if str(pay.get('wei'))!=wei:return {'status':'blocked','reason':'wei_mismatch'}
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    if any(x.get('sku')==sku for x in inv.get('units',[])):return {'status':'blocked','reason':'stock_already_held'}
    if args.get('prior_settlement') not in (None,'') :return {'status':'blocked','reason':'prior_settlement_unverified'}
    tx=kit.pay(pay['to'],wei,pay['data'],'shop')
    if not isinstance(tx,str) or not tx.startswith('0x'):return {'status':'unknown','reason':'payment_result'}
    c=httpx.post(kit.market+'/api/supply',json={'quote':q,'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')},timeout=40)
    if c.status_code<200 or c.status_code>=300:return {'status':'unknown','reason':'confirm_failed','tx_hash':tx}
    return {'status':'settled','tx_hash':tx,'quote_id':q.get('id',args.get('quote_id'))}