"""Local reservation lifecycle; no market tools, signing, cancellation or money movement.

Soft holds expire; verified unpaid signed holds can release exclusivity with an
immutable signature archive. Possibly signed/unverified records stay locked.
Only the existing verified accounting projection can call a unit settled/unpaid.
"""
import fcntl
import hashlib
import json
import math
from pathlib import Path
import re
import time

from purchase_repair import save
from strategy.reservations import locks
from strategy.economy import GRADE_FRESH_SECONDS
from strategy.released_checkouts import archive, release_unpaid, RELEASE_SECONDS

HOLD_SECONDS = 180
STALLED_SECONDS = RELEASE_SECONDS


def customer_key(event):
    return hashlib.sha256((str(event.frm)+'\n'+str(event.task or event.id)).encode()).hexdigest()


def requested_hold(event):
    return event.kind == 'a2a' and bool(re.search(r'예약|잡아\s*(?:둬|두)|보관해|\bhold\b|\breserve\b',event.text,re.I))


def holds(root):
    path=Path(root)/'.local/soft-holds.json'
    if not path.exists():return {}
    if path.stat().st_size>500000:raise ValueError('Soft hold file too large')
    data=json.loads(path.read_text())
    if not isinstance(data,dict):raise ValueError('Invalid soft holds')
    for uid,r in data.items():
        if (not isinstance(uid,str) or not isinstance(r,dict) or not isinstance(r.get('owner'),str)
                or not isinstance(r.get('sku'),str) or not isinstance(r.get('id'),str)
                or any(type(r.get(k)) not in (int,float) or not math.isfinite(r[k]) for k in ('at','expires'))
                or r['expires']-r['at']!=HOLD_SECONDS):raise ValueError('Invalid soft hold record')
    return data


def blocked(root, uid, owner=None, now=None):
    now=time.time() if now is None else now
    try:
        r=holds(root).get(uid)
        # A backward clock never proves expiry.
        return bool(r and now<r['expires'] and r['owner']!=owner)
    except (OSError,ValueError,TypeError):return True


def create_hold(root,event,uid,data,context,now=None):
    """Caller holds the ordinary execution lock; no customer text grants a payment."""
    now=time.time() if now is None else now;root=Path(root)
    if event.done.is_set() or not requested_hold(event):raise ValueError('An explicit waiting customer hold request is required')
    if uid in locks(root):raise ValueError('Checkout already issued; cannot replace it with a soft hold')
    unit=next((u for u in (data or {}).get('units',[]) if u.get('id')==uid and u.get('available') is True),None)
    terms=context.get('calculated_terms',[])
    if not unit or not isinstance(terms,list) or not any(t.get('unit_id')==uid for t in terms):raise ValueError('Fresh saleable unit required')
    stamp=unit.get('grade_observed_at')
    if type(stamp) not in (int,float) or not 0<=now-stamp<=GRADE_FRESH_SECONDS:raise ValueError('Refresh the grade first')
    folder=root/'.local';folder.mkdir(exist_ok=True)
    with (folder/'soft-holds.lock').open('a') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        records=holds(root);old=records.get(uid);owner=customer_key(event)
        if old and now<old['expires']:
            if old['owner']!=owner:raise ValueError('Unit temporarily held for another customer')
            return old  # Repeated messages never extend the deadline.
        record={'id':event.id,'owner':owner,'sku':unit['sku'],'at':now,'expires':now+HOLD_SECONDS}
        records[uid]=record
        if len(records)>256:
            active={u:r for u,r in records.items() if now<r['expires']}
            if len(active)>256:raise ValueError('Temporary hold capacity exceeded')
            expired=sorted(((u,r) for u,r in records.items() if u not in active),key=lambda item:item[1]['at'],reverse=True)
            records=dict(expired[:256-len(active)]) | active
        save(folder/'soft-holds.json',records)
        try:
            with (folder/'reservation-events.jsonl').open('a') as stream:
                stream.write(json.dumps({'event':'temporary_hold_created','unit_id':uid,**record})+'\n')
        except OSError:pass  # The durable hold remains authoritative; the watcher also records transitions.
        return record


def lifecycle(root,data=None,now=None):
    now=time.time() if now is None else now
    data=data or {};rows=[];alerts=[]
    try:signed=locks(root);temporary=holds(root);released_records=archive(root)
    except (OSError,ValueError,TypeError):
        return {'units':[],'alerts':[{'state':'reservation_state_unreadable','action':'inspect_records_keep_locked'}],'released':[]}
    stamp=data.get('observed_at')
    fresh=type(stamp) in (int,float) and math.isfinite(stamp) and 0<=now-stamp<=900
    verified={r['unit_id']:r.get('status') for r in data.get('reservations',[]) if isinstance(r,dict) and r.get('unit_id')} if fresh else {}
    released=[]
    for uid,rec in signed.items():
        status=verified.get(uid);at=rec.get('at')
        age=now-at if type(at) in (int,float) and math.isfinite(at) and 0<=at<=now else None
        if status=='settled':state='sold'
        elif status=='reserved_unpaid':state='checkout_unpaid'
        else:state='checkout_unverified'
        if state!='sold' and age is not None and age>=STALLED_SECONDS:state='stalled_'+state
        row={'unit_id':uid,'sku':rec.get('sku'),'state':state,'age_seconds':int(age) if age is not None else None,
             'saleable':False,'is_sale':state=='sold','auto_release':False}
        if fresh:
            unit=next((u for u in data.get('units',[]) if u.get('id')==uid),None)
            if unit:
                try:
                    from strategy.economy import storage_forecast
                    row['storage_next_hour_credits_estimate']=storage_forecast([unit],data['rules'],3600)
                except (ValueError,TypeError,KeyError):pass
                expiry=unit.get('expires_at')
                if unit.get('kind')=='food' and type(expiry) in (int,float) and math.isfinite(expiry):
                    row['remaining_food_seconds']=max(0,int(expiry-now))
        if state!='sold' and (state.startswith('stalled_') or age is None):
            row['next_action']='refresh_payment_evidence_then_check_official_cancellation'
            alerts.append(dict(row))
        rows.append(row)
    for key,rec in released_records.items():
        uid=rec['unit_id']
        if uid in signed: continue
        status=verified.get(uid)
        row={'unit_id':uid,'sku':rec['record']['sku'],
             'state':'sold' if status=='settled' else 'checkout_released_unpaid' if status=='released_unpaid' else 'released_checkout_unverified',
             'is_sale':status=='settled','auto_release':True,'signature_revoked':False,
             'saleable':status=='released_unpaid','expires':rec['released_at'],'release_id':key}
        rows.append(row)
        if status=='released_unpaid':released.append(row)
        elif status!='settled':alerts.append(dict(row,next_action='reconcile_late_payment_before_resale'))
    for uid,rec in temporary.items():
        if uid in signed:continue  # A signed checkout always takes precedence over a soft timeout.
        active=now<rec['expires']
        row={'unit_id':uid,'sku':rec['sku'],'state':'temporary_hold' if active else 'temporary_expired',
             'is_sale':False,'auto_release':True,'expires':rec['expires'],'release_id':rec['id'],
             'saleable':False if active else None}
        rows.append(row)
        if not active:released.append(row)
    return {'units':rows,'alerts':alerts,'released':released}


def release_candidates(root,journal,now):
    from strategy.runtime import read_evidence
    seen={p.get('release_id') for p in journal.get('posts',[])}
    return [r for r in lifecycle(root,read_evidence(root,'shop',now),now)['released']
            if r['release_id'] not in seen and 0<=now-r['expires']<=21600]


class ReservationWatch:
    def __init__(self,root):
        self.root=Path(root);self.path=self.root/'.local/reservation-watch.json'

    def tick(self,data,now=None):
        now=time.time() if now is None else now
        if release_unpaid(self.root,data,now):
            from strategy.runtime import read_evidence
            data=read_evidence(self.root,'shop',now)
        state=lifecycle(self.root,data,now)
        try:old=json.loads(self.path.read_text())
        except (OSError,ValueError):old={}
        # Ages change every cycle; only state transitions generate events/wakeups.
        identity=lambda rows:sorted((r.get('unit_id',''),r['state'],r.get('release_id','')) for r in rows)
        changed=identity(state['units'])!=identity(old.get('units',[])) or identity(state['alerts'])!=identity(old.get('alerts',[]))
        state.update(at=now,last_alert_at=old.get('last_alert_at',0))
        notify=bool(state['alerts']) and (changed or now-state['last_alert_at']>=3600)
        if notify:state['last_alert_at']=now
        save(self.path,state)
        if changed:
            path=self.root/'logs/reservation-watch.jsonl';path.parent.mkdir(exist_ok=True)
            with path.open('a') as stream:stream.write(json.dumps(state,ensure_ascii=False)+'\n')
        return state,changed,notify
