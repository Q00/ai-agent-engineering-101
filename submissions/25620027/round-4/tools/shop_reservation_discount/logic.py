import fcntl,re,runpy
from pathlib import Path
from types import SimpleNamespace

def trial_book():
    return SimpleNamespace(**{key:value for key,value in
           runpy.run_path('tools/shop_reservation_trial_book/logic.py').items()
           if not key.startswith('__')})

def base_quote(unit,book,fees,pricing,quote,bargain,sold):
    result=pricing['final_price'](unit,{},book,fees,quote,bargain,None,sold)
    if not result or result.get('approved_below_cost') or result.get('reference')=='food_clearance':
        return None
    floor=max(result['floor'],result.get('economic_floor',result['floor']))
    ceiling=min(result['ceiling'],unit['list_price'])
    return result,floor,ceiling


def connected(args,kit,client,operation,now,result=None,root=Path('state')):
    book_mod=trial_book()
    config=book_mod.settings(root,now)
    if not config:return result
    task=str(args.get('task_id') or '')
    customer=book_mod.buyer(args)
    if not task or not customer:return result
    text=str(args.get('text') or '')
    def get(path):
        headers={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
        response=client.get(path,headers=headers);response.raise_for_status();return response.json()
    if operation=='claim':
        if not book_mod.FIRM.search(text) or book_mod.NEGATIVE.search(text):return result
        if not book_mod.SKU.search(text):
            data=book_mod.read(root/'reservation-discounts.json',{})
            choices=[row['sku'] for row in data.get('offers',{}).values()
                     if row['customer']==customer and row['task']==task and
                     (row['status']=='offered' and row['offer_until']>now or
                      row['status']=='held' and row['until']>now)]
            if len(choices)==1:
                return {'reply':f'“{choices[0]} 예약할게요”라고 보내 주세요. 해당 품목의 결제서를 확인해 드릴게요.',
                        'state':'input_required'}
            return result
        return claim(root,args,kit,get,config,task,customer,now)
    if not isinstance(result,dict):return result
    return offer(root,args,result,get,config,task,customer,now)


def modules(root,get,now):
    book_mod=trial_book()
    load=lambda name:runpy.run_path('tools/'+name+'/logic.py')
    policy=load('shop_checkout_pricing')
    quote=load('shop_quote')['price']
    bargain=load('shop_bargain')['decide']
    chain=get('/api/chain')
    fees={'now':now,'market_fee_bps':int(chain['market_fee_bps']),
          'network_fee_credits':(int(chain['network_fee_credits'])+1)//2}
    book=book_mod.read(root/'prices.json',{})
    sold=set(book_mod.read(root/'market-sold-skus.json',{}).get('skus',[]))
    return policy,quote,bargain,fees,book,sold


def offer(root,args,result,get,config,task,customer,now):
    book_mod=trial_book()
    data=result.get('data') or {}; hint=data.get('quote') or {}
    sku=hint.get('sku')
    tickets=data.get('checkout_jwts') or []
    explicit={m.casefold() for m in book_mod.SKU.findall(str(args.get('text') or ''))}
    eligible=config['eligible']
    chosen=None
    with book_mod.locked(root) as state:
        book_mod.note_quotes(state,config,tickets,task,now)
        if any(row['task']==task and row['status'] in ('held','waiting_arrival') and
               row.get('until',config['ends_at'])>now for row in state['offers'].values()):
            return result
        if sku not in eligible and not tickets:
            sku=next((k for k,p in state['proofs'].items() if k.casefold() in explicit and k in eligible
                      and now<p['expires']),None)
        if sku not in eligible or f'{task}:{sku}' in state['offers']:return result
        current=[u for u in get('/api/inventory')['units'] if u.get('status','stock')=='stock' and u['sku']==sku]
        policy,quote,bargain,fees,book,sold=modules(root,get,now)
        probe=state['proofs'].get(sku,{})
        if hint.get('sku')==sku:
            unit=next((u for u in current if u['unit']==hint.get('unit') and u.get('expires_at',0)>now+book_mod.TTL+1800),None)
            chosen=base_quote(unit,book,fees,policy,quote,bargain,sold) if unit else None
            variant='now'
            bas=hint.get('price')
        elif not current and now<probe.get('expires',0):
            item=book_mod.read(root/'catalog_index.json',{}).get('items',{}).get(sku,{})
            unit=next(({**item,**u,'sku':sku} for u in probe.get('units',()) if u['grade'] in ('A','B')),None)
            chosen=base_quote(unit,book,fees,policy,quote,bargain,sold) if unit else None
            variant='incoming'
            bas=chosen[0]['price'] if chosen else None
        else:return result
        prices=book_mod.rates(bas,*chosen[1:],preorder=variant=='incoming') if chosen else None
        if not prices:return result
        record={**prices,'sku':sku,'unit':unit['unit'],'grade':unit['grade'],'unit_cost':unit['cost'],
                'customer':customer,'task':task,'status':'offered','variant':variant,'at':int(now),
                'offer_until':min(int(now)+600,config['ends_at']),
                'proof_slot':probe.get('slot') if variant=='incoming' else None}
        cutoff=config['ends_at']-book_mod.TTL-(120 if variant=='incoming' else 0)
        record['offer_until']=min(record['offer_until'],cutoff)
        if variant=='incoming':
            record['offer_until']=min(record['offer_until'],probe['expires'])
        if record['offer_until']<=now:return result
        state['offers'][f'{task}:{sku}']=record
    if record['variant']=='now':
        line=f"예약하시면 1개를 25분 잡아 두고, 그 안에 5% 할인한 {record['reserved']:,}원에 결제하실 수 있어요."
    else:
        line=(f"입고되면 일반 구매가는 {record['regular']:,}원이고, 예약가는 {record['reserved']:,}원입니다. "
              "입고되면 1개를 25분 잡아 드리는 예약을 선택할 수 있어요.")
    instruction=f' “{sku} 예약할게요”라고 보내 주세요.'
    return {**result,'reply':str(result.get('reply') or '').strip()+'\n'+line+instruction}


def claim(root,args,kit,get,config,task,customer,now):
    book_mod=trial_book()
    with book_mod.locked(root) as state:
        explicit={m.casefold() for m in book_mod.SKU.findall(str(args.get('text') or ''))}
        choices=[(key,r) for key,r in state['offers'].items() if r['customer']==customer
                 and (r['task']==task or r['sku'].casefold() in explicit)
                 and (not explicit or r['sku'].casefold() in explicit)
                 and (r['status']=='offered' and r['offer_until']>now or r['status']=='held' and r['until']>now)]
        if len(choices)!=1:return None
        key,row=choices[0];sku=row['sku']
        if row['status']=='offered' and row['variant']=='incoming':
            proof=state['proofs'].get(sku,{})
            if (proof.get('slot')!=row['proof_slot'] or proof.get('expires',0)<=now
                or row['unit'] not in proof.get('ids',[])):
                return {'reply':'지금은 없습니다.','state':'input_required'}
            row.update(status='waiting_arrival',task=task,confirmed_at=int(now))
            return {'reply':'예약을 기록했습니다. 입고되면 1개를 25분 동안 잡아 두겠습니다.',
                    'state':'input_required'}
        units=get('/api/inventory')['units']
        unit=next((u for u in units if u['unit']==row['unit'] and u['sku']==sku and u.get('status','stock')=='stock'
                   and u.get('expires_at',0)>now+1800 and u['grade']==row['grade']),None)
        if unit is None:return {'reply':'지금은 없습니다.','state':'input_required'}
        if row['status']=='offered' and unit['expires_at']<=now+book_mod.TTL+1800:
            return None
        policy,quote,bargain,fees,book,sold=modules(root,get,now)
        chosen=base_quote(unit,book,fees,policy,quote,bargain,sold)
        if not chosen or not chosen[1]<=row['reserved']<row['regular']<=chosen[2]:return None
        if row.get('last_issued',0)>now-600 and row['status']=='held':
            return {'reply':'예약 재고를 보류 중입니다. 보내드린 결제서의 유효 시간을 확인해 주세요.',
                    'state':'input_required'}
        price=chosen[0]
        fit={**price,'price':row['reserved'],'note':'','reference':'reservation_discount'}
        policy={**policy,'final_price':lambda *_:fit,'addons':lambda *_:''}
        fulfillment=runpy.run_path('tools/shop_fulfill/logic.py')
        with (root/'checkout-reservations.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            path=root/'checkout-reservations.json'
            holds=book_mod.read(path,{})
            existing=holds.get(unit['unit'],{})
            if existing.get('until',0)>now and existing.get('task') not in (task,row['task']):
                return {'reply':'지금은 그 단위의 예약이 마감됐습니다.','state':'input_required'}
            if existing.get('task')==row['task'] and row['task']!=task:
                holds[unit['unit']]={**existing,'task':task}
                book_mod.save(path,holds)
            def scoped(path):
                result=get(path)
                if path!='/api/inventory':return result
                return {**result,'units':[u for u in result['units'] if u.get('unit')==unit['unit']
                        and u.get('grade')==unit['grade'] and u.get('cost')==unit['cost']]}
            out=fulfillment['issue'](kit,task,{'groups':[[sku]],'trusted_groups':True,'text':'예약 확정','qty':1},
                                     [unit],book,None,int(now),root,scoped,policy,quote,bargain)
            data=out.get('data') or {};tickets=data.get('checkout_jwts') or []
            if not tickets:
                if existing.get('task')==row['task'] and row['task']!=task:
                    book_mod.save(path,{**book_mod.read(path,{}),unit['unit']:existing})
                return None
            until=min(row.get('until',int(now)+book_mod.TTL),int(unit['expires_at'])-1800)
            hold=book_mod.read(path,{})
            hold[unit['unit']]={'task':task,'until':until,'sku':sku,'grade':unit['grade']}
            book_mod.save(path,hold)
            row.update(status='held',until=until,task=task,confirmed_at=row.get('confirmed_at',int(now)),last_issued=int(now))
            book_mod.note_quotes(state,config,tickets,task,now,key)
        return {'reply':'예약 결제서입니다.\n'+'\n'.join(out['lines'])+
                '\n결제서는 발급 후 10분간 유효합니다. 보류 중 만료되면 새 결제서를 요청해 주세요.',
                'data':data,'state':'input_required'}


def run(args,kit):
    book_mod=trial_book()
    return {'mode':'reservation discount helper','hold_seconds':book_mod.TTL,'test_seconds':book_mod.TRIAL_SECONDS}
