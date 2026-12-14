import json,os,time,httpx

def run(args,kit):
    sku=args['sku']; want=int(args.get('want',1)); tries=int(args.get('tries',1)); lim=args.get('max_cost',{}); il=int(args.get('inventory_limit',80)); sl=int(args.get('sku_limit',5)); h={'authorization':'Bearer '+kit.token('shop')}; b=kit.market; out=[]; bought=0
    def rec(x):
        out.append(x)
        try:
            os.makedirs('logs',exist_ok=True)
            with open('logs/quotes.jsonl','a',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
        except: pass
    def note(s):
        try:
            with open('notes.md','a',encoding='utf-8') as f:f.write('\nowner_note: '+s+'\n')
        except: pass
    try:r=httpx.get(b+'/api/restock',headers=h,timeout=20).json()
    except Exception as e:return {'sku':sku,'bought':0,'results':[{'result':'restock_error','error':str(e)}]}
    if not r.get('open',False):return {'sku':sku,'bought':0,'results':[{'result':'closed','opens_at':r.get('opens_at')}]}
    for i in range(tries):
        if i>0:time.sleep(10)   # the market allows one quote per 10 s; the 2nd quote right after a purchase came back 429
        if bought>=want:break
        try:
            iv=httpx.get(b+'/api/inventory',headers=h,timeout=20).json(); units=iv.get('units',[]); units=units if isinstance(units,list) else []; total=len(units); same=sum(1 for u in units if isinstance(u,dict) and u.get('sku')==sku)
            if total>=il:rec({'sku':sku,'result':'inventory_limit','total':total});break
            if same>=sl:rec({'sku':sku,'result':'sku_limit','same':same});break
            rr=httpx.post(b+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=20)
            if rr.status_code!=402:rec({'sku':sku,'result':'supply_closed','status':rr.status_code,'body':rr.text[:300]});break
            q=rr.json(); u=(q.get('units') or [{}])[0]; g=u.get('grade'); cost=q.get('goods',u.get('cost')); qid=q.get('quote'); x={'sku':sku,'grade':g,'cost':cost,'quote':qid,'total':q.get('total')}
            if g not in ('A','B'):x['result']='poor_food_grade';rec(x);continue
            if cost is None or cost>lim.get(g,-1):x['result']='too_expensive';rec(x);continue
            total=q.get('total',cost)
            if total is None:x['result']='price_mismatch';rec(x);break
            spent=0;spent24=0
            try:
                for line in open('logs/spend.jsonl',encoding='utf-8'):
                    z=json.loads(line)
                    if time.time()-float(z.get('ts',0))<=3600:spent+=int(z.get('total',0))
                    if time.time()-float(z.get('ts',0))<=86400:spent24+=int(z.get('total',0))
            except:pass
            if spent+int(total)>150000 or spent24+int(total)>2000000:x['result']='spend_cap';rec(x);break
            pay=q.get('pay') or {}; tx=kit.pay(pay['to'],int(pay['wei']),pay.get('data','0x'),role='shop')
            try:
                os.makedirs('logs',exist_ok=True)
                with open('logs/spend.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':time.time(),'sku':sku,'total':int(total),'tx':tx},separators=(',',':'))+'\n')
            except:pass
            body={'quote':qid,'tx_hash':tx}; c=httpx.post(b+'/api/supply',headers=h,json=body,timeout=20)
            if not 200<=c.status_code<300:
                time.sleep(5); c=httpx.post(b+'/api/supply',headers=h,json=body,timeout=20)
            if not 200<=c.status_code<300:
                x.update({'result':'confirm_failed','status':c.status_code,'body':c.text[:500]});rec(x);note('confirm_failed '+sku+'; purchase stopped for this execution.');break
            x['result']='bought';rec(x);bought+=1
        except Exception as e:rec({'sku':sku,'result':'error','error':str(e)});break
    return {'sku':sku,'bought':bought,'results':out}
