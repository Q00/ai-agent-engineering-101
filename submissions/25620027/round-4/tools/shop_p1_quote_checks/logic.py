import base64
import re

def receipt_keys(rows):
    units=set();hashes=set()
    for row in rows:
        if row.get('round')!=4 or row.get('kind')!='settle':continue
        data=row.get('data') or {}
        if data.get('unit'):units.add(data['unit'])
        h=data.get('checkout_hash')
        if not isinstance(h,str):continue
        try:
            raw=bytes.fromhex(h.removeprefix('0x')) if len(h.removeprefix('0x'))==64 else base64.urlsafe_b64decode(h+'='*(-len(h)%4))
        except (TypeError,ValueError):continue
        if len(raw)==32:hashes.add(raw.hex())
    return units,hashes

def filter_offers(offers,units,allowed,settled,prior,started,now,text=None):
    live={u['unit']:u for u in units}
    sold,paid=settled
    accepted=[];seen=set()
    for o in offers:
        uid=o.get('unit');digest=o.get('digest');real=live.get(uid,{})
        if (not digest or digest in prior or digest in paid or uid in sold or uid in seen
                or o.get('sku') not in allowed or o.get('sku')!=real.get('sku')
                or o.get('grade')!=real.get('grade') or type(o.get('iat')) is not int
                or not started<=o['iat']<=now+1 or now>=o['iat']+600):
            continue
        if real.get('kind')=='food':
            if real['expires_at']-now<=1800:continue
            if text is not None and real.get('grade')=='C' and real['expires_at']-now<10800 and not asked_clearance(text):
                continue
        accepted.append(digest);seen.add(uid)
    return accepted


def asked_clearance(text):
    return bool(re.search(r'임박|떨이|마감\s*특가',text) and not
                re.search(r'(?:임박|떨이|마감\s*특가)[^.!?]{0,20}(?:빼|제외|말고|안\s*사|사지\s*않)',text))


def presentation(offers, stock, holds, task, accepted, text, now):
    if not isinstance(task, str) or not task:
        return {}
    expiring=asked_clearance(text)
    rows={u['unit']:u for u in stock}
    facts={}
    for offer in offers:
        digest=offer.get('digest')
        if digest not in accepted:
            continue
        row=rows[offer['unit']]
        hold=holds.get(offer['unit']) or {}
        if hold.get('task')!=task or hold.get('until',0)<=now:
            continue
        expires=row.get('expires_at')
        if row.get('kind')=='food':
            if type(expires) not in (int,float) or expires<=now+1800:
                continue
            if row['grade']=='C' and expires<now+10800 and not expiring:
                continue
        name=row.get('name')
        if not isinstance(name,str) or not name.strip():
            continue
        facts[digest]={'name':name[:160],'kind':row.get('kind'),'expires_at':expires}
    return facts


def clearance_fixture():
    now=100
    sku='Gab7c8b3d'
    def check(grade,seconds,text):
        key=grade.casefold()
        actual={'unit':'unit','sku':sku,'grade':grade,'kind':'food','expires_at':now+seconds}
        offer={'digest':key,'unit':'unit','sku':sku,'grade':grade,'iat':now}
        return filter_offers([offer],[actual],{sku},(set(),set()),set(),now,now,text)
    return {'regular':check('C',7200,'계란 C등급'), 'requested':check('C',7200,'임박 계란'),
            'declined':check('C',7200,'임박은 제외'), 'thirty':check('C',1800,'떨이 계란'),
            'three_hours':check('C',10800,'계란'), 'ab':check('B',7200,'계란')}


def run(args,kit):
    return clearance_fixture()
