from collections import Counter
from datetime import datetime

EGG='Gab7c8b3d'
TV='G7f82f04e'
TEA='G0746760c'
STAPLES={'G0d8316fb','G045659e8','G82c2dc86','G02f9f99c'}
PAYDAY=int(datetime.fromisoformat('2026-11-26T22:00:00+09:00').timestamp())


def usable_ab(units,now,qualified=None):
    active=Counter()
    for u in units:
        if u.get('grade') not in ('A','B') or u.get('status','stock')!='stock':continue
        if u.get('kind')=='food' and (u.get('expires_at') or 0)<=now+1800:continue
        active[u['sku']]+=1
    if qualified is not None:
        active=Counter({sku:min(qty,qualified[sku]) for sku,qty in active.items()})
    return active


def rank(orders,catalog,ab,signal,turn):
    def key(row):
        sku=row[0]; item=catalog.get(sku,{})
        long=item.get('kind')=='food' and (item.get('shelf_hours') or 0)>=168
        group=0 if sku in STAPLES else 1 if long else 2
        tea=sku==TEA and turn.get(sku,(0,0))[0]>0
        proof=signal.get(sku,{})
        net=proof.get('net',0) if not proof.get('unknown') else 0
        return group,not tea,ab[sku],-net,sku.casefold()
    return sorted((x for x in orders if x[0]!=TV),key=key)


def register_payday(state,slot):
    slots=state.get('payday_20261126_slots',[])
    if PAYDAY<=slot<PAYDAY+3600 and slot not in slots and len(slots)<2:
        slots=sorted([*slots,slot])
        state['payday_20261126_slots']=slots
    return slots if slot in slots else []


def payday_room(slots,rows,shop,gas):
    charged={}
    if not slots:return None
    for r in rows:
        d=r['data']
        if r['kind']!='supply' or r['round']!=4 or d.get('shop')!=shop:continue
        if not any(window<=r['ts']<window+180 for window in slots):continue
        cost=(d.get('total'),d.get('storage',0),d.get('fees',0))
        if any(type(n) is not int or n<0 for n in cost):raise ValueError('invalid payday debit')
        charged[d.get('tx_hash') or r['seq']]=(sum(cost)+gas,d.get('qty',0) if d['sku']==EGG else 0)
    total=sum(x[0] for x in charged.values())
    eggs=sum(x[1] for x in charged.values())
    return {'spent_credits':total,'eggs':eggs,'remaining':max(0,150000-total),'egg_remaining':max(0,8-eggs)}


def run(args,kit):
    return {'priority':'primary fish and kimchi, long-life, remaining','payday_credits':150000,'payday_eggs':8}
