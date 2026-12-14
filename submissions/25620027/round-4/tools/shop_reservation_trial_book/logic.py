import fcntl,hashlib,json,re,runpy,time
from contextlib import contextmanager
from pathlib import Path

TTL=1500
TRIAL_SECONDS=21600
EXCLUDED=frozenset({'Gab7c8b3d','G02f9f99c','G7f82f04e','G6e208aec'})
SKU=re.compile(r'(?<![a-z0-9])G[0-9a-f]{8}(?![a-z0-9])',re.I)
FIRM=re.compile(r'예약\s*(?:할게|하겠|합니다|해\s*주세|확정)|(?:25\s*분)?\s*잡아\s*주세')
NEGATIVE=re.compile(r'취소|안\s*할|없이|않|필요\s*없|가능한가|(?:된다|있다)면')
EGG_KIMCHI=re.compile(r'계란|달걀|(?:계|유정|대|특)란|김치|깍두기')


def read(path,default):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default


def save(path,data):
    temp=path.with_suffix('.discount-new')
    temp.write_text(json.dumps(data,ensure_ascii=False)+'\n')
    temp.replace(path)


def rows_for(catalog,score):
    picks={}
    for row in score:
        sku=row.get('sku'); item=catalog.get(sku,{})
        rev=row.get('rev'); net=row.get('net')
        if sku in EXCLUDED or item.get('kind')!='food' or EGG_KIMCHI.search(item.get('name','')):continue
        if not (0<item.get('list_price',0)<=50000 and type(rev) in (int,float) and rev>0
                and type(net) in (int,float) and 100*net>=15*rev):continue
        picks[sku]={'net':net,'revenue':rev,'margin':round(net/rev,4)}
    return picks


def settings(root,now):
    data=read(root/'reservation-discount-trial.json',{})
    if not data.get('enabled') or not data.get('started_at',now)<=now<data.get('ends_at',now):
        return {}
    return data


def buyer(args):
    return str(args.get('claimed_from') or '').strip().casefold()[:100]


def rates(base,floor,ceiling,preorder=False):
    if not all(type(x) is int for x in (base,floor,ceiling)) or not 0<floor<=base<=ceiling:return None
    regular=(105*base+99)//100 if preorder else base
    price=base if preorder else 95*base//100
    return {'regular':regular,'reserved':price} if floor<=price<regular<=ceiling else None


@contextmanager
def locked(root):
    with (root/'reservation-discounts.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        path=root/'reservation-discounts.json'
        state=read(path,{'offers':{},'proofs':{},'incoming':{},'quotes':{}})
        before=json.dumps(state,ensure_ascii=False)
        yield state
        if json.dumps(state,ensure_ascii=False)!=before:save(path,state)


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest() if isinstance(token,str) and token else None


def note_quotes(state,config,tickets,task,now,reservation=None):
    for ticket in tickets:
        sku=ticket.get('sku')
        if sku not in config['eligible']:continue
        digest=token_digest(ticket.get('checkout_jwt'))
        if digest and digest not in state['quotes']:
            state['quotes'][digest]={'sku':sku,'unit':ticket.get('unit'),'task':task,
                                     'at':int(now),'reservation':reservation}


def remember_supply(root,sku,quoted,slot,now,cap,chain):
    config=settings(root,now)
    if sku not in config.get('eligible',{}):return
    units=quoted.get('units') or []
    cost=quoted.get('total')
    ids=[u.get('unit') or u.get('id') for u in units]
    pay=quoted.get('pay') or {}
    digest=token_digest(quoted.get('quote'))
    try:
        valid_pay=(digest and pay.get('data')=='0x'+digest and chain['credit_wei']>0
                   and int(pay['wei'])==cost*chain['credit_wei']
                   and str(pay.get('to')).lower()==str(chain['market_address']).lower())
    except (KeyError,ValueError,TypeError):
        valid_pay=False
    if (not valid_pay or type(cost) is not int or cost<=0 or cost>cap or not ids or not all(isinstance(s,str) for s in ids)
        or any(type(u.get('expires_at')) not in (int,float) or u['expires_at']<now+21600
               or u.get('grade') not in ('A','B','C') or type(u.get('cost')) is not int for u in units)
        or all(u['grade']=='C' for u in units)):
        return
    with locked(root) as state:
        ttl=quoted.get('expires_in',120)
        if type(ttl) is not int or ttl<20:return
        state['proofs'][sku]={'at':int(now),'expires':int(min(now+120,now+ttl,slot+180)),'slot':slot,'ids':ids,
                              'units':[{'unit':uid,'grade':u['grade'],'cost':u['cost'],'expires_at':u['expires_at']}
                                       for uid,u in zip(ids,units)]}


def mark_arrival(root,sku,receipt,units,now):
    if sku not in settings(root,now).get('eligible',{}):return
    with locked(root) as state:
        p=state['proofs'].get(sku,{})
        if not p or set(p['ids'])!=set(receipt.get('units',())):return
        rows=sorted(((k,row) for k,row in state['offers'].items() if row['sku']==sku
                     and row['status']=='waiting_arrival' and row.get('proof_slot')==p['slot']),
                    key=lambda x:x[1]['at'])
        valid=[u for u in units if u.get('unit') in p['ids'] and u.get('grade') in ('A','B')
               and (u.get('expires_at') or 0)>=now+21600]
        if not rows or not valid:return
        with (root/'checkout-reservations.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            path=root/'checkout-reservations.json'
            holds=read(path,{})
            available=[u for u in valid if holds.get(u['unit'],{}).get('until',0)<=now]
            for (key,row),unit in zip(rows,available):
                uid=unit['unit']
                if (unit['grade'],unit['cost'])!=(row['grade'],row['unit_cost']):continue
                until=int(now)+TTL
                row.update(status='held',unit=uid,until=until,arrived_at=int(now))
                state['incoming'][uid]={'sku':sku,'booking':key,'reserved':row['reserved'],
                                        'regular':row['regular'],'expires':config_end(root)}
                holds[uid]={'task':row['task'],'sku':sku,'grade':unit['grade'],'until':until}
            save(path,holds)


def config_end(root):
    return read(root/'reservation-discount-trial.json',{}).get('ends_at',0)


def books_for_sale(root,now):
    return read(root/'reservation-discounts.json',{}).get('incoming',{}) if settings(root,now) else {}

def public_price(root,unit,price,now,schedule=None):
    if not price or price.get('reference')=='reservation_discount':return price
    incoming=(books_for_sale(root,now) if schedule is None else schedule).get(unit['unit'],{})
    if incoming.get('sku')!=unit['sku'] or incoming.get('expires',0)<=now:return price
    amount=incoming['regular']
    floor=price.get('floor',price.get('grade_floor'))
    ceiling=price.get('ceiling',price.get('grade_ceiling'))
    if not (type(floor) is int and type(ceiling) is int
            and max(floor,price.get('economic_floor',0))<=amount<=ceiling):return price
    return {**price,'price':amount,'note':''}


def reserved_scope(root,text,offers,now):
    if not settings(root,now) or not FIRM.search(text) or NEGATIVE.search(text):
        return set()
    state=read(root/'reservation-discounts.json',{})
    quotes=state.get('quotes',{})
    bookings=state.get('offers',{})
    allowed=set()
    for offer in offers:
        quoted=quotes.get(offer.get('digest'),{})
        held=bookings.get(quoted.get('reservation'),{})
        if (held.get('status')=='held' and held.get('until',0)>now
            and quoted.get('sku')==held.get('sku')==offer.get('sku')
            and held.get('unit')==quoted.get('unit')==offer.get('unit')):
            allowed.add(offer['sku'])
    return allowed


def run(args,kit):
    return {'hold_seconds':TTL,'trial_seconds':TRIAL_SECONDS}
