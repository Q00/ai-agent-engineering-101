import hashlib
from pathlib import Path
ALLOWED={'tools/.deprecated/shop_checkout_status@8/logic.py','tools/.deprecated/shop_checkout_status@8/test.py','tools/safe_supply_one/logic.py','tools/safe_supply_one/test.py','tools/.deprecated/kimchi_customer_checkout@4/logic.py','evaluation/price-and-demand-claude/frozen-checkout-v9.py','evaluation/demand-pilot-50-claude/frozen-safe-supply-kimchi-v4.py','demand_pilot_guard.py','demand_pilot.py','evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json','tools/safe_supply_demand/logic.py','tools/generic_sku_checkout/logic.py','evaluation/market-pricing-claude/frozen-forum3.py','evaluation/forum-engagement-claude/frozen-v1-source.py','discount_quote.py','evaluation/recurring-trade-100/OWNER_APPROVAL.json','recurring_trade_guard.py','evaluation/recurring-trade-100/VERIFIED_SOLD_UNITS.json','evaluation/recurring-trade-100/EXECUTOR_CONTRACT.md'}
MAX_LIMIT=4000
def run(args,kit):
 if not isinstance(args,dict):return {'ok':False,'error':'args must be object'}
 file=args.get('file');offset=args.get('offset',0);limit=args.get('limit',MAX_LIMIT)
 if not isinstance(file,str) or file not in ALLOWED:return {'ok':False,'error':'file not allowed'}
 if type(offset) is not int or type(limit) is not int or offset<0 or limit<0 or limit>MAX_LIMIT:return {'ok':False,'error':'invalid range'}
 try:
  raw=Path(file).read_bytes();text=raw.decode('utf-8')
 except Exception as e:return {'ok':False,'error':'read failed','detail':type(e).__name__}
 return {'ok':True,'file':file,'offset':offset,'limit':limit,'total_length':len(text),'sha256':hashlib.sha256(raw).hexdigest(),'content':text[offset:offset+limit]}
