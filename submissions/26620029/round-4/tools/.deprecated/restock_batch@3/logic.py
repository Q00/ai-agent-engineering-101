import json, pathlib, time, httpx

def run(args, kit):
    statep=pathlib.Path('state/restock_batch.json')
    try: state=json.loads(statep.read_text(encoding='utf-8'))
    except Exception: state=[]
    candidates=args.get('candidates')
    if candidates is None:
        try: candidates=json.loads((pathlib.Path('playbook')/'r4_candidates.json').read_text(encoding='utf-8')).get('candidates',[])
        except Exception: candidates=[]
    if not isinstance(candidates,list): return {'ok':False,'error':'candidates list required'}
    used={x.get('quote') for x in state}; out=[]; started=time.monotonic(); last=0
    # Best-effort public inventory lookup; callers may also provide inventory.
    inv=args.get('inventory',{})
    for x in candidates[:10]:
        if time.monotonic()-started>=150: break
        sku=str(x.get('sku','')); lp=float(x.get('list_price',0) or 0)
        if not sku or not lp or '쌀' in str(x.get('name',x.get('title',''))): continue
        iv=inv.get(sku,0) if isinstance(inv,dict) else 0
        if iv>=2: continue
        exp=x.get('expires_at'); qty=2
        if exp:
            try:
                from datetime import datetime,timezone
                z=datetime.fromisoformat(str(exp).replace('Z','+00:00'))
                if (z-datetime.now(timezone.utc)).total_seconds()<=172800: qty=1
            except Exception: pass
        wait=max(0,10-(time.monotonic()-last))
        if wait: time.sleep(wait)
        try: r=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':qty},timeout=25)
        except Exception as e: out.append({'sku':sku,'status':'quote_error','error':str(e)}); continue
        last=time.monotonic()
        if r.status_code==429:
            try: w=float(r.json().get('wait',r.headers.get('retry-after',5)))
            except Exception: w=5
            return {'ok':True,'window_closed':True,'wait':w,'results':out}
        try: q=r.json()
        except Exception: q={}
        if r.status_code not in (200,402): out.append({'sku':sku,'status':'quote_failed','http':r.status_code}); continue
        d=q.get('data',{}) if isinstance(q.get('data',{}),dict) else {}
        quote=str(q.get('quote',d.get('quote',''))); total=int(q.get('total',d.get('total',0)) or 0); pay=q.get('pay',d.get('pay')) or {}
        if not quote or not total or not pay.get('to') or not pay.get('wei'): continue
        if total/qty>lp*.65 or quote in used: continue
        try:
            b=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15).json(); bal=int(b['result'],16)//10**15
            saf=json.loads((pathlib.Path('playbook')/'safety.json').read_text())
            floor=max(int(saf.get('cash_floor_min',20000)),int(float(saf.get('cash_floor_ratio',.30))*float(saf.get('start_credits') or bal)))
        except Exception: continue
        if total>bal*.10 or bal-total<floor: out.append({'sku':sku,'status':'cash_guard_block'}); continue
        rec={'sku':sku,'quote':quote,'total':total,'status':'sending'}; state.append(rec); used.add(quote); statep.parent.mkdir(exist_ok=True); statep.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8')
        rec['tx_hash']=kit.pay(pay['to'],int(pay['wei']),str(pay.get('data','0x')),role='shop')
        rr=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'quote':quote,'tx_hash':rec['tx_hash']},timeout=30)
        rec['status']='submitted' if rr.status_code<300 else 'submit_failed'; statep.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8'); out.append({'sku':sku,'status':rec['status'],'total':total})
    return {'ok':True,'results':out}
