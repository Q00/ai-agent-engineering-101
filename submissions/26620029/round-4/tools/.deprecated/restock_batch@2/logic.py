import json, pathlib, time, httpx

def run(args, kit):
    candidates=args.get('candidates') or []
    if not isinstance(candidates,list): return {'ok':False,'error':'candidates list required'}
    statep=pathlib.Path('state/restock_batch.json')
    try: state=json.loads(statep.read_text(encoding='utf-8'))
    except Exception: state=[]
    used={x.get('quote') for x in state}; out=[]; started=time.monotonic(); last_quote=0
    for item in candidates[:10]:
        if time.monotonic()-started>=150: break
        sku=str(item.get('sku','')); lp=float(item.get('list_price',0)); qty=2
        if not sku or lp<=0: out.append({'sku':sku,'status':'invalid'}); continue
        wait=max(0,10-(time.monotonic()-last_quote))
        if wait: time.sleep(wait)
        try:
            r=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':qty},timeout=25)
        except Exception as e:
            out.append({'sku':sku,'status':'quote_error','error':str(e)}); continue
        last_quote=time.monotonic()
        if r.status_code==429:
            try: w=float(r.json().get('wait',r.headers.get('retry-after',5)))
            except Exception: w=5
            return {'ok':True,'window_closed':True,'wait':w,'results':out}
        try: qd=r.json()
        except Exception: qd={'text':r.text}
        if r.status_code not in (200,402):
            out.append({'sku':sku,'status':'quote_failed','http':r.status_code,'data':qd}); continue
        d=qd.get('data',{}) if isinstance(qd.get('data',{}),dict) else {}
        quote=str(qd.get('quote',d.get('quote',''))); total=int(qd.get('total',d.get('total',0)) or 0)
        pay=qd.get('pay',d.get('pay')) or {}
        if not quote or total<=0 or not pay.get('to') or not pay.get('wei'):
            out.append({'sku':sku,'status':'bad_quote','data':qd}); continue
        if total/qty>lp*.65: out.append({'sku':sku,'status':'skip_expensive','unit_cost':total/qty}); continue
        if quote in used: out.append({'sku':sku,'status':'already_recorded','quote':quote}); continue
        try:
            balr=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15).json(); bal=int(balr['result'],16)//10**15
            saf=json.loads(pathlib.Path('playbook/safety.json').read_text(encoding='utf-8')); floor=max(int(saf.get('cash_floor_min',20000)),int(float(saf.get('cash_floor_ratio',.30))*float(saf.get('start_credits') or bal)))
        except Exception as e: out.append({'sku':sku,'status':'balance_error','error':str(e)}); continue
        if total>float(saf.get('max_single_buy_ratio',.10))*bal or bal-total<floor: out.append({'sku':sku,'status':'cash_guard_block','balance':bal,'total':total}); continue
        rec={'sku':sku,'quote':quote,'total':total,'status':'sending'}; state.append(rec); used.add(quote); statep.parent.mkdir(exist_ok=True); statep.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8')
        tx=kit.pay(pay['to'],int(pay['wei']),str(pay.get('data','0x')),role='shop'); rec['tx_hash']=tx
        rr=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'quote':quote,'tx_hash':tx},timeout=30)
        try: rec['response']=rr.json()
        except Exception: rec['response']={'text':rr.text}
        rec['status']='submitted' if rr.status_code<300 else 'submit_failed'; statep.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8'); out.append({'sku':sku,'status':rec['status'],'total':total,'tx_hash':tx})
    return {'ok':True,'results':out}
