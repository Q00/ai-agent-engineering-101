import time, json, math, re
from pathlib import Path
import httpx

ATTEMPT = Path('pilot_attempt.json')
APPROVAL = Path('pilot_approval.json')

def I(x):
    if isinstance(x,bool) or not isinstance(x,(int,str)) or not str(x).isascii() or not str(x).isdigit():
        raise ValueError('invalid integer')
    return int(x)

def epoch(x):
    if isinstance(x,float) and math.isfinite(x) and x>=0: return math.floor(x)
    return I(x)

def approval(sku,grade,cap,target):
    a=json.loads(APPROVAL.read_text(encoding='utf-8-sig'))
    if a.get('approved') is not True or a.get('sku')!=sku or a.get('grade')!=grade or I(a['qty'])!=1 or I(a['max_cost'])!=cap or I(a['target_price'])!=target or I(a['expires_at'])<=time.time():
        raise ValueError('invalid or expired owner approval')
    return a

def run(a,kit):
    tx=None; claimed=False; cost=None
    try:
        qo=a.get('quote_only',True)
        if type(qo) is not bool: raise ValueError('quote_only must be boolean')
        sku=a['sku']; grade=a['grade']; qty=I(a.get('qty',1)); cap=I(a['max_cost']); target=I(a['target_price']); minimum=I(a.get('min_profit',0))
        if (sku,grade,qty)!=('G08f8a849','B',1) or not 0<cap<=11714 or target!=13228: raise ValueError('only bounded rice pilot is allowed')
        if not qo:
            if ATTEMPT.exists(): raise ValueError('duplicate attempt; reconcile first')
            approval(sku,grade,cap,target)
        h={'Authorization':'Bearer '+kit.token('shop')}
        def get(path):
            r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); return r.json()
        chain=get('/api/chain'); bps=I(chain['market_fee_bps']); fee=I(chain['network_fee_credits']); scale=I(chain['credit_wei']); addr=chain['market_address']
        if chain.get('network')!='maroo-testnet' or I(chain['chain_id'])!=450815 or bps>=10000 or fee%2 or scale<=0 or not isinstance(addr,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',addr): raise ValueError('unexpected chain facts')
        inv=get('/api/inventory'); units=inv['units']; current=sum(I(u['cost']) for u in units)
        if current>50000 or any(u.get('sku')==sku for u in units): raise ValueError('inventory constraint')
        if not qo:
            w=get('/api/restock')
            if w.get('open') is not True or epoch(w['closes_at'])-epoch(w['now'])<35: raise ValueError('restock window unavailable')
        start=time.monotonic()
        q=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=20)
        if q.status_code!=402: raise ValueError('expected HTTP 402 quote, got '+str(q.status_code))
        d=q.json(); quote=d['quote']; us=d['units']
        if not isinstance(quote,str) or not quote.strip() or not isinstance(us,list) or len(us)!=1: raise ValueError('invalid quote')
        u=us[0]; unit=u['unit']
        if not isinstance(unit,str) or not unit or u['sku']!=sku or u['grade']!=grade or u['kind']!='food': raise ValueError('quote unit mismatch')
        cost=I(d['total']); goods=I(d['goods']); storage=I(d['storage']); fees=I(d['forum_fees'])
        exp=epoch(u['expires_at']); ttl=min(120,I(d.get('expires_in',120)))
        net=target-target*bps//10000-fee//2-cost
        if cost<=0 or cost>cap or I(u['cost'])!=goods or goods!=cost or storage!=0 or fees!=0 or exp-time.time()<604800 or net<minimum or net*100<cost*10 or current+cost>50000 or I(inv['balance'])<cost or ttl<=time.monotonic()-start:
            raise ValueError('unsafe or insufficient-profit quote')
        p=d['pay']; payee=p['to']; wei=I(p['wei']); data=p['data']
        if not isinstance(payee,str) or payee.lower()!=addr.lower() or wei!=cost*scale or not isinstance(data,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',data): raise ValueError('invalid payment details')
        report={'bought':False,'eligible_estimate':True,'total':cost,'expires_at':exp,'net_estimate':net}
        if qo: return report
        # Re-read live funds and stock, and recheck time and approval just before payment.
        latest=get('/api/inventory'); stock=latest['units']
        if I(latest['balance'])<cost or sum(I(x['cost']) for x in stock)+cost>50000 or any(x.get('sku')==sku for x in stock): raise ValueError('inventory or balance changed')
        approval(sku,grade,cap,target)
        if ttl-(time.monotonic()-start)<35: raise ValueError('quote too old')
        record={'sku':sku,'grade':grade,'qty':1,'unit':unit,'quote':quote,'total':cost,'created_at':int(time.time()),'state':'payment_pending'}
        with ATTEMPT.open('x',encoding='utf-8') as f:
            claimed=True; json.dump(record,f); f.flush()
        # The exclusive marker stays even if a later check or payment fails.
        approval(sku,grade,cap,target)
        if ttl-(time.monotonic()-start)<35: raise ValueError('quote too old after lock')
        tx=kit.pay(payee,wei,data,role='shop')
        if not isinstance(tx,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx) or int(tx,16)==0: raise ValueError('payment unconfirmed')
        record.update(tx_hash=tx,state='confirmation_pending')
        ATTEMPT.write_text(json.dumps(record),encoding='utf-8')
        r=httpx.post(kit.market+'/api/supply',headers=h,json={'quote':quote,'tx_hash':tx},timeout=20); r.raise_for_status()
        result=r.json(); received=result['units']
        if I(result['total'])!=cost or not isinstance(received,list) or len(received)!=1: raise ValueError('confirmation mismatch')
        item=received[0]
        if item['unit']!=unit or item['sku']!=sku or item['grade']!=grade or I(item['cost'])!=cost or epoch(item['expires_at'])!=exp: raise ValueError('confirmed unit mismatch')
        record['state']='confirmed'; ATTEMPT.write_text(json.dumps(record),encoding='utf-8')
        return dict(report,bought=True,tx_hash=tx,confirmation=result)
    except Exception as e:
        return {'bought':False,'eligible_estimate':False,'reason':str(e),'tx_hash':tx,'reconcile_required':claimed or (not a.get('quote_only',True) and ATTEMPT.exists())}
