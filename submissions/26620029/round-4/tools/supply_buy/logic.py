import json,pathlib,httpx

def run(args,kit):
    q=str(args.get('quote','')); pay=args.get('pay') or {}; total=int(args.get('total',0))
    if not q or not pay.get('to') or not pay.get('wei') or total<=0: return {'ok':False,'error':'quote,total,pay required'}
    p=pathlib.Path('state/supply_payments.json')
    try: records=json.loads(p.read_text(encoding='utf-8'))
    except Exception: records=[]
    if any(x.get('quote')==q for x in records): return {'ok':False,'error':'quote already used'}
    tx=kit.pay(pay['to'],int(pay['wei']),str(pay.get('data','0x')),role='shop')
    records.append({'quote':q,'tx_hash':tx,'total':total})
    p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(records,ensure_ascii=False),encoding='utf-8')
    r=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'quote':q,'tx_hash':tx},timeout=30)
    try: data=r.json()
    except Exception: data={'text':r.text}
    return {'status':r.status_code,'tx_hash':tx,'data':data}
