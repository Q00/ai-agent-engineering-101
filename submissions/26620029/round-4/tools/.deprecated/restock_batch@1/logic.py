import json, pathlib, time, httpx

def run(args, kit):
    candidates=args.get('candidates') or []
    if not isinstance(candidates,list): return {'ok':False,'error':'candidates list required'}
    statep=pathlib.Path('state/restock_batch.json')
    try: state=json.loads(statep.read_text(encoding='utf-8'))
    except Exception: state=[]
    used={x.get('quote') for x in state}
    out=[]
    for item in candidates[:10]:
        sku=str(item.get('sku','')); lp=float(item.get('list_price',0)); qty=2
        if not sku or lp<=0: out.append({'sku':sku,'status':'invalid'}); continue
        # 견적 요청(창 닫힘 429이면 서버가 준 wait만큼 기다린 뒤 재시도)
        for attempt in range(4):
            try:
                r=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':qty},timeout=25)
                if r.status_code!=429: break
                try: w=float(r.json().get('wait',r.headers.get('retry-after',5)))
                except Exception: w=5
                time.sleep(min(max(w,1),120))
            except Exception as e:
                out.append({'sku':sku,'status':'quote_error','error':str(e)}); r=None; break
        if r is None: continue
        try: qd=r.json()
        except Exception: qd={'text':r.text}
        if r.status_code!=200:
            out.append({'sku':sku,'status':'quote_failed','http':r.status_code,'data':qd}); continue
        # 시장 응답의 일반적 quote/total/pay 구조를 수용
        quote=str(qd.get('quote',qd.get('data',{}).get('quote','')))
        total=int(qd.get('total',qd.get('data',{}).get('total',0)) or 0)
        pay=qd.get('pay',qd.get('data',{}).get('pay')) or {}
        if not quote or total<=0 or not pay.get('to') or not pay.get('wei'):
            out.append({'sku':sku,'status':'bad_quote','data':qd}); continue
        unit=total/qty
        if unit>lp*0.65:
            out.append({'sku':sku,'status':'skip_expensive','unit_cost':unit,'list_price':lp}); continue
        if quote in used:
            out.append({'sku':sku,'status':'already_recorded','quote':quote}); continue
        # 내부 cash_guard 동등 계산: 현재 잔고, floor=max(20000,30% 시작잔고), 1회 10%
        try:
            balr=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15).json()
            bal=int(balr['result'],16)//10**15
        except Exception as e:
            out.append({'sku':sku,'status':'balance_error','error':str(e)}); continue
        try:
            saf=json.loads(pathlib.Path('playbook/safety.json').read_text(encoding='utf-8'))
        except Exception: saf={'cash_floor_min':20000,'cash_floor_ratio':0.30,'max_single_buy_ratio':0.10}
        start=saf.get('start_credits') or bal
        floor=max(int(saf.get('cash_floor_min',20000)),int(float(saf.get('cash_floor_ratio',.30))*start))
        if total>float(saf.get('max_single_buy_ratio',.10))*bal or bal-total<floor:
            out.append({'sku':sku,'status':'cash_guard_block','balance':bal,'total':total,'floor':floor}); continue
        # 기록 후 결제하여 재시작 시 같은 quote를 재결제하지 않음
        rec={'sku':sku,'quote':quote,'total':total,'status':'sending'}
        state.append(rec); statep.parent.mkdir(exist_ok=True); statep.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8'); used.add(quote)
        tx=kit.pay(pay['to'],int(pay['wei']),str(pay.get('data','0x')),role='shop')
        rec['tx_hash']=tx
        rr=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'quote':quote,'tx_hash':tx},timeout=30)
        try: data=rr.json()
        except Exception: data={'text':rr.text}
        rec['status']='submitted' if rr.status_code<300 else 'submit_failed'; rec['response']=data
        statep.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8')
        out.append({'sku':sku,'status':rec['status'],'total':total,'tx_hash':tx,'data':data})
    return {'ok':True,'results':out}
