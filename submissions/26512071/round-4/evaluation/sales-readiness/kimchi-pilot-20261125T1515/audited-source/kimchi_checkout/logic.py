import json, os, time, hashlib

def run(args, kit):
    sku=args.get('sku'); qty=args.get('qty'); quote=args.get('quote')
    if sku!='G02f9f99c' or qty!=1 or not isinstance(quote,dict):
        return {'ok':False,'reason':'exact_kimchi_sku_qty_required'}
    required=['quote_id','sku','qty','total','currency','pay','units','expires_at']
    if any(k not in quote for k in required): return {'ok':False,'reason':'incomplete_quote'}
    if quote['sku']!=sku or quote['qty']!=1 or quote['currency']!='credits': return {'ok':False,'reason':'quote_binding_mismatch'}
    if not isinstance(quote['total'],int) or quote['total']<=0: return {'ok':False,'reason':'invalid_total'}
    pay=quote['pay']
    if not isinstance(pay,dict) or not isinstance(pay.get('to'),str) or not isinstance(pay.get('wei'),(str,int)) or not isinstance(pay.get('data'),str): return {'ok':False,'reason':'invalid_pay'}
    if len(quote['units'])!=1: return {'ok':False,'reason':'unit_qty_mismatch'}
    u=quote['units'][0]
    if u.get('sku')!=sku or not u.get('unit') or u.get('kind')!='food': return {'ok':False,'reason':'unit_binding_mismatch'}
    if not isinstance(u.get('expires_at'),(int,float)) or u['expires_at']<=int(time.time()): return {'ok':False,'reason':'expired_food'}
    cert=u.get('cert')
    if not isinstance(cert,dict) or not isinstance(cert.get('cert'),dict) or not cert.get('sig'): return {'ok':False,'reason':'missing_certificate'}
    if cert['cert'].get('unit')!=u['unit'] or cert['cert'].get('sku')!=sku: return {'ok':False,'reason':'certificate_binding_mismatch'}
    if quote['total']>20000: return {'ok':False,'reason':'cap_exceeded'}
    state={'state':'validated','quote_id':quote['quote_id'],'sku':sku,'qty':1,'validated_at':int(time.time()),'quote_sha256':hashlib.sha256(kit.canon(quote)).hexdigest()}
    with open(os.path.join(os.getcwd(),'kimchi_checkout_state_v1.json'),'w',encoding='utf-8') as f: json.dump(state,f,separators=(',',':'),sort_keys=True)
    return {'ok':True,'state':state,'purchase_authorized':False}
