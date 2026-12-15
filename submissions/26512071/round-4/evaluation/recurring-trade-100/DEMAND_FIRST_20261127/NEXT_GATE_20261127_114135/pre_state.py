import hashlib,json,os,sys,time,psutil
R=sys.argv[1]
def h(p):
  try:return hashlib.sha256(open(os.path.join(R,p),'rb').read()).hexdigest()
  except Exception as e:return 'ERR:'+type(e).__name__
fs=['tools/safe_restock_100/logic.py','tools/safe_restock_100/permission.yml','tools/safe_restock_100/test.py','tools/safe_restock_100/forge.json','tools/.deprecated/safe_restock_100@5/logic.py','tools/kimchi_customer_checkout/logic.py','tools/generic_sku_checkout/logic.py','tools/shop_customer_gateway/logic.py','.kit/recurring_trade_100_v1.sqlite3.init.json','tools/index.json']
a=psutil.Process(65312)
print(json.dumps({'at':time.time(),'sha256':{f:h(f) for f in fs},'forge_jsonl_lines':sum(1 for _ in open(R+'/logs/forge.jsonl',encoding='utf-8')),'react_jsonl_lines':sum(1 for _ in open(R+'/logs/react.jsonl',encoding='utf-8')),'actor':{'pid':65312,'birth':a.create_time()},'demand_bound_restock_100_exists':os.path.exists(R+'/tools/demand_bound_restock_100')},indent=1))
