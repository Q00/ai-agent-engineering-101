import json, os, time

SKU='G02f9f99c'
STATE='kimchi_customer_authority_v1.json'

def run(args, kit):
    if not isinstance(args,dict): return {'ok':False,'reason':'invalid_args'}
    if args.get('sku')!=SKU or args.get('qty')!=1:
        return {'ok':False,'reason':'exact_kimchi_sku_quantity_required'}
    customer=args.get('customer_ref'); quote=args.get('quote_id')
    price=args.get('price_credits'); cw=args.get('credit_wei'); exp=args.get('expires_at')
    if not isinstance(customer,str) or not customer or not isinstance(quote,str) or not quote:
        return {'ok':False,'reason':'customer_and_quote_required'}
    if not isinstance(price,int) or price<=0 or not isinstance(cw,int) or cw<=0:
        return {'ok':False,'reason':'strict_price_mapping_required'}
    if not isinstance(exp,int) or exp<=int(time.time()):
        return {'ok':False,'reason':'quote_expired_or_invalid'}
    payload={'state':'kimchi-customer-authority-v1','sku':SKU,'qty':1,'customer_ref':customer,'quote_id':quote,'price_credits':price,'credit_wei':cw,'expires_at':exp}
    if not args.get('go',False):
        return {'ok':True,'authorized':False,'purchase_authorized':False,'payload':payload}
    if not kit.testing and os.path.exists(STATE):
        return {'ok':False,'reason':'existing_authority_preserved_and_no_duplicate'}
    token=kit.sign_jwt(payload,'shop')
    record={'payload':payload,'jwt':token,'created_at':int(time.time())}
    if not kit.testing:
        with open(STATE,'x',encoding='utf-8') as f:
            json.dump(record,f,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    return {'ok':True,'authorized':True,'purchase_authorized':False,'state':STATE,'payload':payload,'jwt':token}
