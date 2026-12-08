import json,time,os,importlib.util,httpx

def run(args,kit):
 now=time.time(); h={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=15,headers=h) as c:
  rows=[]; after=-2000
  while True:
   r=c.get(kit.market+'/api/ledger',params={'after':after}); r.raise_for_status(); page=r.json(); rows.extend(page)
   if len(page)<500: break
   nxt=page[-1]['seq']
   if nxt==after: raise ValueError('ledger stalled')
   after=nxt
 try:
  with open('our_urls.json',encoding='utf-8') as f: urls={str(x).rstrip('/') for x in json.load(f)}
 except (OSError,ValueError): return {'error':'가게 URL 기록 없음'}
 urls.add(kit.shop_url.rstrip('/'))
 try:
  with open('restock_after_sale.json',encoding='utf-8') as f: done=set(str(x) for x in json.load(f).get('done',[]))
 except (OSError,ValueError): done=set()
 done.add('119390')
 sales=[e for e in rows if e.get('kind')=='settle' and e.get('ts',0)>=now-21600 and str(e.get('data',{}).get('shop','')).rstrip('/') in urls and str(e.get('seq')) not in done and (e.get('data',{}).get('sku') or e.get('data',{}).get('item'))]
 bysku={}
 for e in sales: bysku.setdefault(e['data'].get('sku') or e['data'].get('item'),[]).append(str(e['seq']))
 with open('restock_after_sale.json','w',encoding='utf-8') as f: json.dump({'done':sorted(done)},f,ensure_ascii=False)
 if not args.get('execute'): return {'pending':bysku,'execute':False}
 if not args.get('max_total') or not args.get('fresh_budget'): return {'error':'매입 한도 필요','pending':bysku}
 path=os.path.join('tools','stock_buy','logic.py')
 if not os.path.isfile(path): return {'error':'stock_buy 원본 경로 확인 필요','path':path,'pending':bysku}
 spec=importlib.util.spec_from_file_location('stock_buy_reuse',path); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
 results={}
 for sku,seqs in bysku.items():
  result=mod.run({'sku':sku,'max_total':args['max_total'],'fresh_budget':args['fresh_budget']},kit); results[sku]=result
  items=result.get('results',[]) if isinstance(result,dict) else []
  if isinstance(items,dict): items=list(items.values())
  if any(isinstance(x,dict) and (x.get('status') in (200,201) or x.get('error')=='신선 재고 한도') for x in items): done.update(seqs)
 with open('restock_after_sale.json','w',encoding='utf-8') as f: json.dump({'done':sorted(done)},f,ensure_ascii=False)
 return {'results':results,'pending_count':len(sales)}
