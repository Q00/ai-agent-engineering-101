import hashlib,json

def simulate(events):
 s={'offers':{},'payments':{},'settled':set(),'refunds':set(),'released':False,'blocked':False}
 for e in events:
  op=e['op']
  if op=='offer':
   h=hashlib.sha256(e['jwt'].encode()).hexdigest(); s['offers'][h]={'unit':e['unit'],'replaces':e.get('replaces')}
  elif op=='payment':
   tx=e['tx']; old=s['payments'].get(tx)
   if old and old!=e: s['blocked']=True
   else: s['payments'][tx]=e
   if s['released']: s['blocked']=True
  elif op=='settle': s['settled'].add(e['tx'])
  elif op=='release':
   # Observation cannot prove future absence of payment: no expiry or revocation.
   s['blocked']=True
  elif op=='refund':
   p=s['payments'].get(e['tx'])
   if not p or e['tx'] in s['settled'] or e['tx'] in s['refunds'] or e['to'].lower()!=p['sender'].lower() or not e.get('receipt_final') or e.get('gas_wei') is None: s['blocked']=True
   else: s['refunds'].add(e['tx'])
 return {'offers':s['offers'],'payments':s['payments'],'settled':sorted(s['settled']),'refunds':sorted(s['refunds']),'released':s['released'],'blocked':s['blocked']}
def run(args,kit):
 return {'mode':'offline simulation only','release_enabled':False,'automatic_refund_enabled':False,'persistence_implemented':False,'chain_scanning_implemented':False,'events_result':simulate(args.get('events',[])),'warning':'No expiry or revocation: observed absence of payment cannot make release safe. Real operation requires persistent atomic state, finalized chain and ledger reconciliation, and operator approval.'}

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import time
import uuid

STATE = 'reservation-state.json'
HOLD_SECONDS = 1800


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        if default is None:
            raise
        return default


def atomic_json(path, value):
    temporary = path + '.tmp'
    with open(temporary, 'w', encoding='utf-8') as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temporary, path)


@contextmanager
def reservation_lock(path='offers.json.lock'):
    with open(path, 'a+', encoding='utf-8') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def journal():
    state = read_json(STATE, {'version': 1, 'units': {}, 'dirty': {}, 'alerts': {}})
    if (state.get('version') != 1 or
            any(not isinstance(state.get(key), dict) for key in ('units', 'dirty', 'alerts'))):
        raise ValueError('reservation journal is invalid')
    return state


def set_card(unit, quantity, listing=None, grade=None, message=None):
    with reservation_lock('card.json.lock'):
        card = read_json('card.json')
        rows = [p for p in card['products'] if p.get('unit') == unit]
        if len(rows) != 1:
            raise ValueError('expected exactly one public listing')
        row = rows[0]
        if listing:
            if any(row.get(k) != listing.get(k) for k in ('unit', 'sku', 'price')):
                raise ValueError('public listing changed during reservation')
            row.update(listing)
        row['quantity'] = quantity
        if grade is not None:
            row['grade'] = grade
        if message is not None:
            row['purchase_method'] = message
        atomic_json('card.json', card)


def project(state, unit):
    action = state['dirty'][unit]
    try:
        set_card(unit, **action)
    except (OSError, ValueError, KeyError) as exc:
        state['alerts']['card:' + unit] = f'{unit}: 카드 반영 실패 또는 변경 충돌 ({type(exc).__name__}); 재시도 예정'
        atomic_json(STATE, state)
        return False
    state['dirty'].pop(unit, None)
    state['alerts'].pop('card:' + unit, None)
    atomic_json(STATE, state)
    return True


def create_hold(state, unit, listing, row, now, route, agreed=None, min_profit=0):
    if unit in state.get('blocked',{}) or unit in state['units'] or unit in read_json('offers.json', {}) or unit in read_json('offers.archive.json', {}):
        raise ValueError('unit is already reserved')
    cutoff = row.get('expires_at')
    until = min(now + HOLD_SECONDS, cutoff - 3600) if cutoff else now + HOLD_SECONDS
    if until <= now or listing.get('quantity') != 1:
        raise ValueError('listing unavailable or cutoff reached')
    entry = {'phase': 'held', 'reference': uuid.uuid4().hex, 'started': now, 'until': int(until),
             'route': route, 'sku': row['sku'], 'grade': row['grade'], 'price': listing['price'],
             'expiry': cutoff, 'listing': listing.copy(), 'min_profit': min_profit}
    if agreed is not None:
        entry['buyer'] = agreed
    state['units'][unit] = entry
    state['dirty'][unit] = {'quantity': 0, 'message': '구매 준비 확인 중 · 임시 예약'}
    atomic_json(STATE, state)
    project(state, unit)
    return entry


def begin_issuance(state, unit, entry, reference, price, route, args, now):
    if (unit in state.get('blocked',{}) or entry['phase'] != 'held' or entry['reference'] != reference or entry['price'] != price
            or entry['route'] != route or (entry.get('buyer') and args.get('buyer') != entry['buyer'])):
        raise ValueError('matching temporary reservation required')
    if now >= entry['until']:
        raise ValueError('temporary reservation expired')
    if args.get('ready') is not True or type(args.get('budget')) is not int or args['budget'] < price:
        raise ValueError('immediate payment readiness and adequate budget required')
    if unit in read_json('offers.json', {}) or unit in read_json('offers.archive.json', {}):
        raise ValueError('existing signed reservation')
    entry.update(phase='issuing', issuing_at=now)
    state['dirty'][unit] = {'quantity': 0, 'message': '결제서 발급 처리 중 · 신규 판매 중지'}
    atomic_json(STATE, state)
    offers = read_json('offers.json', {})
    offers[unit] = now
    atomic_json('offers.json', offers)
    project(state, unit)


def finish_issuance(state, unit, token, address, now):
    entry = state['units'][unit]
    entry.update(phase='delivery_unknown', digest='0x'+hashlib.sha256(token.encode()).hexdigest(),
                 issued_at=now, payee=address)
    state['dirty'][unit] = {'quantity': 0, 'message': '결제서 발급 · 예약 중'}
    atomic_json(STATE, state)
    project(state, unit)


def available_listing(unit, sku, grade, price, allow_reserved=False):
    rows = [p for p in read_json('card.json')['products'] if p.get('unit') == unit
            and p.get('sku') == sku and p.get('grade') == grade and p.get('price') == price]
    if len(rows) != 1 or rows[0].get('quantity') not in ((0, 1) if allow_reserved else (1,)):
        raise ValueError('public price or stock mismatch')
    return rows[0]


def context():
    # Loaded by the other forged tools from the same operating directory.
    return journal()


def maintenance(state, inventory, events, payments, now):
    """Apply authenticated inventory and complete, independently sourced payment observations."""
    offers = read_json('offers.json', {})
    for unit, entry in list(state['units'].items()):
        phase = entry['phase']
        event = events.get(unit)
        if event and event['kind'] in ('settle', 'expire'):
            if phase != event['kind']:
                entry['phase'] = event['kind']
                state['dirty'][unit] = {'quantity': 0, 'message': '판매 완료' if event['kind']=='settle' else '소비기한 만료'}
                atomic_json(STATE, state)
            if event['kind']=='settle':
                verified=payments.get(unit, '조회 불확실')
                expected=event['data'].get('tx_hash')
                if not expected or (verified.startswith('확정 입금') and not verified.endswith(expected)):
                    verified+=' · 원장 거래 해시 대조 불가 또는 불일치'
                state['alerts']['settle:'+unit]=f"{unit}: 원장 정산 #{event['seq']} · {verified}"
                state['alerts'].pop('payment:'+unit,None)
                state['alerts'].pop('late:'+unit,None)
            elif event['kind']=='expire':
                state['alerts'].pop('late:'+unit,None)
                if payments.get(unit,'').startswith(('확정 입금','중복','입금 주소')):
                    state['alerts']['payment:'+unit]=f'{unit}: 소비기한 만료 후 결제 대조 · {payments[unit]}'
        elif phase=='held' and now>=entry['until']:
            if unit in state.get('blocked',{}):
                continue
            if unit in offers:
                state['alerts']['conflict:'+unit] = f'{unit}: 임시 예약과 서명 예약 충돌; 유지'
                continue
            if inventory is None:
                state['alerts']['inventory:'+unit] = f'{unit}: 인증 재고 검증 전 공개 수량 복구 보류'
                continue
            row=inventory.get(unit)
            state['units'].pop(unit)
            state['alerts'].pop('inventory:'+unit,None)
            if row and row['sku']==entry['sku'] and row['grade']==entry['grade'] and (not row.get('expires_at') or now<row['expires_at']-3600):
                state['dirty'][unit]={'quantity':1,'listing':entry['listing'],'grade':row['grade']}
            else:
                state['dirty'][unit]={'quantity':0,'message':'신규 발급 종료 또는 재고 없음'}
            atomic_json(STATE,state)
        elif phase in ('issuing','delivery_unknown','sent','legacy'):
            reference=entry.get('sent_at') or entry.get('issued_at') or entry.get('issuing_at') or entry.get('started',now)
            if now<reference+HOLD_SECONDS:
                continue
            payment=payments.get(unit,'unknown')
            state['alerts']['late:'+unit]=f'{unit}: 예약 30분 초과; 입금 {payment}, 정산 미확인, 예약 유지'
    atomic_json(STATE,state)
    for unit in tuple(state['dirty']):
        project(state, unit)
    return state['alerts']


def run(args, kit):
    # Keep the historic simulation available for its original callers.
    if 'events' in args:
        return {'events_result':simulate(args['events']), 'release_enabled':False,'automatic_refund_enabled':False}
    with reservation_lock():
        state=journal()
        return {'units': {u:{k:v.get(k) for k in ('phase','started','until','route')} for u,v in state['units'].items()},
                'alerts':state['alerts']}


MARKET='https://market.ourolabs.ai'
EXPLORER='https://explorer-testnet.maroo.io/blockscout/api/v2'
RPC='https://rpc-testnet.maroo.io'
APP='http://127.0.0.1:8801'
SHOP='quick_shelf'


def classify_payment(entry, incoming, confirmed, fees):
    if incoming is None:
        return '조회 불확실'
    digests=set(entry.get('digests',[])) | {entry.get('digest')}
    matches=[x for x in incoming if (x.get('raw_input') or '').lower() in digests]
    if not matches:
        return '미확인' if not (digests-{None}) else '일치 없음'
    if len(matches)!=1:
        return '중복 입금 의심'
    tx=matches[0]
    digest=(tx.get('raw_input') or '').lower()
    price=entry.get('prices_by_digest',{}).get(digest,entry['price'])
    amount=price-price*fees['market_fee_bps']//10000-fees['network_fee_credits']//2
    receiver=(tx.get('to') or {}).get('hash','').lower()
    if receiver!=entry.get('payee','').lower() or int(tx.get('value') or 0)!=amount*fees['credit_wei']:
        return '입금 주소·금액 불일치'
    if not confirmed(tx):
        return '영수증/최종성 검증 대기'
    return f'확정 입금 {amount}크레딧 · {tx["hash"]}'


def verify_public(expected, observed):
    by_unit={}
    for item in observed:
        by_unit.setdefault(item.get('unit'),[]).append(item)
    return [
        unit for unit, details in expected.items()
        if len(by_unit.get(unit,[]))!=1
        or tuple(by_unit[unit][0].get(key) for key in ('sku','grade','price','quantity'))!=details
    ]


def monitor():
    import sys
    import httpx
    root=Path.cwd()
    sys.path.insert(0,str(root/'runtime/v5.2'))
    import market_kit as mk

    client=httpx.Client(timeout=10,headers={'User-Agent':'Mozilla/5.0'})
    key=mk.load_key(root/'shop_wallet.key')
    session=mk.Market(MARKET,os.environ.get('MARKET_OWNER'))
    cursor=60777
    events={}
    registered=None
    alert_deadline=30
    previous_error=None
    next_card_check=0
    public_url=None

    def get(url,**kwargs):
        res=client.get(url,**kwargs)
        res.raise_for_status()
        return res.json()

    def rpc(method,*params):
        res=client.post(RPC,json={'jsonrpc':'2.0','id':1,'method':method,'params':params})
        res.raise_for_status()
        result=res.json()
        if 'result' not in result:
            raise ValueError('chain RPC result unavailable')
        return result['result']

    def notify(items):
        if not items:
            return
        for offset in range(0,len(items),7):
            group=items[offset:offset+7]
            text='예약·입금 점검\n'+'\n'.join(value for _,value in group)
            previous=get(APP+'/api/state')['chat']
            if not any(x.get('who')=='예약감시' and x.get('text')==text for x in previous):
                try:
                    client.post(APP+'/api/chat',json={'user':'예약감시','text':text},timeout=25).raise_for_status()
                except httpx.TimeoutException:
                    pass
            if not any(x.get('who')=='예약감시' and x.get('text')==text for x in get(APP+'/api/state')['chat']):
                raise ValueError('operator alert not visible in miniapp')
            with reservation_lock():
                state=journal()
                sent=state.setdefault('notified',{})
                sent.update(group)
                atomic_json(STATE,state)

    with open('reservation-monitor.lock','a+',encoding='utf-8') as singleton:
        fcntl.flock(singleton,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print('reservation monitor started',flush=True)
        while True:
            try:
                needs_scan=False
                with reservation_lock():
                    snapshot=journal()
                    cursor=snapshot.get('cursor',cursor)
                    events=snapshot.get('events',events)
                    entries=snapshot['units']
                    needs_scan=bool(snapshot.get('released')) or any(v['phase'] in ('issuing','delivery_unknown','sent','legacy','settle','expire') for v in entries.values())
                page=get(f'{MARKET}/api/ledger?after={cursor}')
                while page:
                    for e in page:
                        d=e['data']
                        unit_ids=d.get('units') or ([d['unit']] if d.get('unit') else [])
                        for unit in unit_ids:
                            if e['kind'] in ('settle','expire') and (unit in entries or d.get('shop') in (SHOP,registered)):
                                events[unit]=e
                    cursor=page[-1]['seq']
                    if len(page)<500:
                        break
                    page=get(f'{MARKET}/api/ledger?after={cursor}')
                inbound=None
                chain_error=None
                final_block=None
                fees=None
                if needs_scan:
                    try:
                        fees=get(MARKET+'/api/chain')
                        origin=f'{EXPLORER}/addresses/{key.address}/transactions'
                        incoming=[]
                        params={'filter':'to'}
                        seen_pages=set()
                        while params:
                            fingerprint=json.dumps(params,sort_keys=True)
                            if fingerprint in seen_pages or len(seen_pages)>=40:
                                raise ValueError('inbound pagination incomplete')
                            seen_pages.add(fingerprint)
                            response=get(origin,params=params)
                            incoming.extend(response['items'])
                            next_page=response.get('next_page_params')
                            params={'filter':'to',**next_page} if next_page else None
                        inbound=incoming
                        if incoming:
                            try:
                                final_block=rpc('eth_getBlockByNumber','finalized',False)
                            except (OSError,ValueError,httpx.HTTPError):
                                final_block=None
                    except (OSError,ValueError,KeyError,httpx.HTTPError) as exc:
                        chain_error=type(exc).__name__
                def finalized(tx):
                    if not final_block or not tx.get('hash'):
                        return False
                    try:
                        receipt=rpc('eth_getTransactionReceipt',tx['hash'])
                        return (receipt and receipt['status']=='0x1'
                                and int(receipt['blockNumber'],16)<=int(final_block['number'],16)
                                and receipt['to'].lower()==key.address.lower())
                    except (OSError,ValueError,KeyError,httpx.HTTPError):
                        return False
                now=int(time.time())
                payments={u:classify_payment(e,inbound,finalized,fees) for u,e in entries.items()}
                needs_inventory=any(e['phase']=='held' and now>=e['until'] for e in entries.values())
                inventory=None
                if needs_inventory:
                    try:
                        if not registered:
                            shops=get(MARKET+'/api/shops')['shops']
                            registered=next(s['url'] for s in shops if s['name']==SHOP and s['pubkey'].lower()==key.address.lower())
                            session.join('shop',SHOP,key,registered,tries=1)
                        inventory={x['unit']:x for x in get(MARKET+'/api/inventory',
                                  headers={'Authorization':'Bearer '+session.token['shop']})['units']}
                    except (Exception,SystemExit):
                        registered=None
                public_result=None
                if now>=next_card_check:
                    next_card_check=now+90
                    try:
                        if not public_url:
                            public_url=next(s['url'] for s in get(MARKET+'/api/shops')['shops'] if s['name']==SHOP)
                        public_result=get(public_url+'/.well-known/agent-card.json')['products']
                    except (OSError,ValueError,KeyError,StopIteration,httpx.HTTPError):
                        public_url=None
                        public_result=[]
                delivered={}
                # Seller's signed response evidence is local. A missing record stays delivery_unknown.
                with (root/'logs/react.jsonl').open(encoding='utf-8') as log:
                    log.seek(snapshot.get('log_offset',0))
                    while True:
                        position=log.tell()
                        line=log.readline()
                        if not line:
                            break
                        try:
                            row=json.loads(line)
                        except ValueError:
                            log.seek(position)
                            break
                        args=row.get('args') or {}
                        data=args.get('data')
                        jwt=data.get('checkout_jwt') if isinstance(data,dict) else None
                        if row.get('action')=='reply' and row.get('observation')=='sent' and isinstance(jwt,str):
                            delivered['0x'+hashlib.sha256(jwt.encode()).hexdigest()]=row.get('ts')
                    offset=log.tell()
                with reservation_lock():
                    state=journal()
                    state.update(cursor=cursor,events=events,log_offset=offset)
                    for unit, entry in state.get('released',{}).items():
                        status=classify_payment(entry,inbound,finalized,fees)
                        if status.startswith(('확정 입금','중복','입금 주소','영수증')):
                            state['alerts']['released-payment:'+unit]=f'{unit}: 해제된 과거 결제서에 대한 예외 입금 · {status}'
                            if unit not in state.setdefault('blocked',{}):
                                state['blocked'][unit]=status
                                state['dirty'][unit]={'quantity':0,'message':'과거 결제서 입금 대조 중 · 판매 중지'}
                                atomic_json(STATE,state)
                    for unit,entry in state['units'].items():
                        if entry['phase']=='delivery_unknown' and entry.get('digest') in delivered:
                            entry.update(phase='sent',sent_at=delivered[entry['digest']])
                    if chain_error:
                        state['alerts']['chain']='입금 확인 API 오류: '+chain_error+' · 상태 불확실'
                    else:
                        state['alerts'].pop('chain',None)
                        state.get('notified',{}).pop('chain',None)
                    for unit,entry in state['units'].items():
                        if unit in snapshot['units'] and payments.get(unit,'').startswith(('중복','입금 주소','확정 입금')) and unit not in events:
                            state['alerts']['payment:'+unit]=f'{unit}: {payments[unit]} · 공식 정산 없음'
                    for p in read_json('card.json')['products']:
                        uid=p.get('unit')
                        if uid in state['units'] and p.get('quantity')!=0 and uid not in state['dirty']:
                            state['dirty'][uid]={'quantity':0,'message':'예약 또는 발급 완료로 신규 판매 중지'}
                    alerts=maintenance(state,inventory,events,payments,now)
                    if public_result is not None:
                        tracked=set(state['units']) | set(state.get('released',{}))
                        expected={p['unit']:tuple(p.get(k) for k in ('sku','grade','price','quantity'))
                                  for p in read_json('card.json')['products'] if p.get('unit') in tracked}
                        bad=verify_public(expected,public_result)
                        if bad:
                            state['alerts']['public-card']='외부 공개 카드 확인/수량 대조 실패; 다음 점검에서 재확인: '+', '.join(bad)
                            next_card_check=now+30
                        else:
                            state['alerts'].pop('public-card',None)
                            state.get('notified',{}).pop('public-card',None)
                        atomic_json(STATE,state)
                    items=[item for item in alerts.items() if state.get('notified',{}).get(item[0])!=item[1]]
                notify(items)
                previous_error=None
            except (Exception,SystemExit) as exc:
                err=f'{type(exc).__name__}: {exc}'
                if err!=previous_error:
                    print('reservation monitor error:',err,flush=True)
                    previous_error=err
                    try:
                        notify([('monitor-error','예약 자동 대조 장애: '+type(exc).__name__)])
                    except Exception:
                        pass
            time.sleep(alert_deadline)


if __name__=='__main__' and __import__('sys').argv[1:]==['watch']:
    monitor()
