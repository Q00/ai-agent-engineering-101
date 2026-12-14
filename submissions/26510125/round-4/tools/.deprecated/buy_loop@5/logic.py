import json, os, httpx

def run(args, kit):
    sku=args['sku']; want=int(args.get('want',1)); tries=int(args.get('tries',1))
    limits=args.get('max_cost',{}); invlim=int(args.get('inventory_limit',80)); skulim=int(args.get('sku_limit',5))
    h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market; out=[]; bought=0
    def record(x):
        out.append(x)
        try:
            os.makedirs('logs',exist_ok=True)
            with open('logs/quotes.jsonl','a',encoding='utf-8') as f: f.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
        except Exception: pass
    try: rest=httpx.get(base+'/api/restock',headers=h,timeout=20).json()
    except Exception as e: return {'sku':sku,'bought':0,'results':[{'result':'restock_error','error':str(e)}]}
    if not rest.get('open',False): return {'sku':sku,'bought':0,'results':[{'result':'closed','opens_at':rest.get('opens_at')}]}
    for _ in range(tries):
        if bought>=want: break
        try:
            iv=httpx.get(base+'/api/inventory',headers=h,timeout=20).json()
            units=iv.get('inventory',iv.get('items',[])); total=len(units) if isinstance(units,list) else int(iv.get('count',0))
            same=sum(1 for u in units if isinstance(u,dict) and u.get('sku')==sku) if isinstance(units,list) else 0
            if total>=invlim: record({'result':'inventory_limit','total':total}); break
            if same>=skulim: record({'result':'sku_limit','same':same}); break
            r=httpx.post(base+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=20)
            if r.status_code!=402: record({'result':'supply_closed','status':r.status_code,'body':r.text[:300]}); break
            q=r.json(); u=(q.get('units') or [{}])[0]; grade=u.get('grade'); cost=u.get('cost'); qid=q.get('quote')
            x={'sku':sku,'grade':grade,'cost':cost,'quote':qid}
            if grade not in ('A','B'): x['result']='poor_food_grade'; record(x); continue
            if cost is None or cost>limits.get(grade, -1): x['result']='too_expensive'; record(x); continue
            totalpay=q.get('total',cost)
            if totalpay!=cost: x['result']='price_mismatch'; record(x); break
            tx=kit.pay(q.get('pay'),int(totalpay),q.get('data','0x'),role='shop')
            c=httpx.post(base+'/api/supply',headers=h,json={'quote':qid,'tx_hash':tx},timeout=20)
            if not 200<=c.status_code<300:
                x.update({'result':'confirm_failed','status':c.status_code,'body':c.text[:500]}); record(x)
                try:
                    with open('notes.md','a',encoding='utf-8') as f: f.write('\nowner_note: confirm_failed '+sku+'; purchase stopped for this execution.\n')
                except Exception: pass
                break
            x['result']='bought'; record(x); bought+=1
        except Exception as e: record({'result':'error','error':str(e)}); break
    return {'sku':sku,'bought':bought,'results':out}
