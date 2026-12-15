import importlib.util

def run(args,kit):
 items=args.get('items',[])
 if not isinstance(items,list) or not items or len(items)>10:
  return {'error':'items는 1~10개 품목 목록이어야 합니다.'}
 spec=importlib.util.spec_from_file_location('existing_shop_front','tools/shop_front/logic.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 results=[]
 for item in items:
  obj={'text':item} if isinstance(item,str) else item if isinstance(item,dict) else {}
  text=obj.get('text') or obj.get('name') or obj.get('sku') or ''
  if not text:
   results.append({'item':'','reply':'상품을 확인해 주세요.','data':None});continue
  call={'text':text,'claimed_from':args.get('claimed_from',''),'context_id':args.get('context_id'),'task_id':args.get('task_id'),'history':[]}
  if obj.get('sku'):call['data']={'sku':obj['sku']}
  if args.get('dry_run'):call['dry_run']=True
  try:
   result=mod.run(call,kit)
   results.append({'item':text,'reply':result.get('reply',''),'data':result.get('data'),'state':result.get('state')})
  except Exception as e:
   results.append({'item':text,'reply':'견적을 확인하지 못했습니다. 다시 문의해 주세요.','data':None,'error':str(e)[:160]})
 return {'reply':'\n'.join(x['item']+': '+x['reply'] for x in results),'data':{'items':results},'state':'input_required'}
