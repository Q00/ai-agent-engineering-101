ALLOWED={'evaluation/sales-readiness/existing-offer-20261125T094841/requirements.md','evaluation/sales-readiness/existing-offer-20261125T094841/rules-decision.md','tools/shop_checkout_status/logic.py','tools/shop_checkout_status/permission.yml','tools/publish_shop_card/logic.py','tools/publish_shop_card/permission.yml','evaluation/sales-readiness/final-concurrency-20261125T010847/checkout-source.py','tools/.deprecated/shop_checkout_status@34/logic.py','tools/.deprecated/shop_checkout_status@28/logic.py','tools/.deprecated/shop_checkout_status@28/permission.yml'}
def run(args,kit):
 if not isinstance(args,dict) or args.get('file') not in ALLOWED:return {'ok':False,'error':'file_not_allowed'}
 name=args['file'];offset=args.get('offset',0);limit=args.get('limit',6000)
 if type(offset)!=int or type(limit)!=int or offset<0 or limit<0 or limit>6000:return {'ok':False,'error':'invalid_range'}
 try:
  with open(name,encoding='utf-8') as f:text=f.read()
  return {'ok':True,'file':name,'offset':offset,'limit':limit,'total_length':len(text),'text':text[offset:offset+limit]}
 except Exception:return {'ok':False,'error':'read_failed'}