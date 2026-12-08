"""Durable history of released local holds. Issued JWTs remain valid evidence."""
from strategy.economy import GRADE_FRESH_SECONDS
import hashlib
import json
import math
import os
from pathlib import Path

RELEASE_SECONDS = 180
SCAN_MAX_AGE = 300


def observation_hashes(root):
    return {name: hashlib.sha256((Path(root)/'state/shop'/name).read_bytes()).hexdigest()
            for name in ('evidence_raw.json', 'evidence.json')}


def record_completed_scan(root, started, finished, observed_at):
    """Harness-only receipt of a completed reader; never retimestamp observations."""
    durable_save(Path(root)/'.local/completed-accounting-scan.json',
                 {'started': started, 'finished': finished, 'observed_at': observed_at,
                  'sha256': observation_hashes(root)})


def release_evidence_fresh(root, at, now):
    if type(at) not in (int, float) or not math.isfinite(at) or not 0 <= now-at <= SCAN_MAX_AGE:
        return False
    if now-at <= 60:
        return True
    try:
        scan = json.loads((Path(root)/'.local/completed-accounting-scan.json').read_text())
        # A long scan is usable for 60 seconds after completion, with a hard
        # five-minute age limit on its OLDEST observation. This does not claim
        # the balance/ledger were reread at completion. Fresh stock and complete
        # independent accounting are still required by release_unpaid below.
        return (all(type(scan[k]) in (int, float) and math.isfinite(scan[k])
                    for k in ('started', 'finished', 'observed_at'))
                and scan['observed_at'] == at
                and math.floor(scan['started']) <= at <= scan['finished'] <= now
                and 0 <= now-scan['finished'] <= 60
                and scan['sha256'] == observation_hashes(root))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def durable_save(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    with tmp.open('w') as stream:
        json.dump(value,stream,ensure_ascii=False);stream.flush();os.fsync(stream.fileno())
    os.replace(tmp,path)
    fd=os.open(path.parent,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)


def archive(root):
    path = Path(root)/'.local/released-checkouts.json'
    if not path.exists(): return {}
    if path.stat().st_size > 5_000_000: raise ValueError('Released checkout archive too large')
    rows = json.loads(path.read_text())
    if not isinstance(rows,dict): raise ValueError('Invalid released checkout archive')
    for key,row in rows.items():
        rec=row.get('record') if isinstance(row,dict) else None
        if (not isinstance(rec,dict) or not isinstance(rec.get('checkout_jwt'),str)
                or key != hashlib.sha256(rec['checkout_jwt'].encode()).hexdigest()
                or not isinstance(row.get('unit_id'),str)
                or type(row.get('released_at')) not in (int,float)
                or not math.isfinite(row['released_at']) or row['released_at'] < 0):
            raise ValueError('Invalid released checkout record')
    return rows


def all_records(root, active):
    """Deduplicate the archive-first crash window, never different signatures."""
    rows={key:(r['unit_id'],r['record']) for key,r in archive(root).items()}
    for uid,rec in active.items():
        token=rec.get('checkout_jwt')
        if not isinstance(token,str): raise ValueError('Unfinished reservation')
        key=hashlib.sha256(token.encode()).hexdigest()
        if key in rows and rows[key]!=(uid,rec): raise ValueError('Conflicting archived reservation')
        rows[key]=(uid,rec)
    return list(rows.values())


def release_unpaid(root,data,now):
    """Caller holds the shop execution lock. Archive before removing local hold.

    Requires the complete existing accounting proof, fresh stock, zero unknown
    outgoing obligations and an observation AFTER the 3-minute hold deadline.
    This releases exclusivity, NOT the signature; late payments still reconcile.
    """
    from strategy.reservations import locks
    if not isinstance(data,dict): return []
    at=data.get('observed_at'); proof=data.get('purchase_reconciliation') or {}
    if (not release_evidence_fresh(root,at,now)
            or proof.get('checked_at')!=at or proof.get('pending_outgoing_wei')!=0
            or data.get('errors') or data.get('service',{}).get('unresolved')): return []
    # Recompute from original files while serialized with tool execution. A
    # model-written projection alone cannot authorize releasing an issued JWT.
    from strategy.purchased import purchased_only
    from strategy.observations import saved_raw
    raw=json.loads((Path(root)/'state/shop/evidence.json').read_text())
    actual=purchased_only(root,saved_raw(root),raw)
    if not actual or actual['checked_at']!=at or actual['reservation_states']!=proof.get('reservation_states'):return []
    states=proof.get('reservation_states',{}); records=locks(root); history=archive(root); released=[]
    for uid,rec in list(records.items()):
        stamp=rec.get('at')
        if (rec.get('state')!='reserved' or type(stamp) not in (int,float)
                or not 0<=stamp<=at-RELEASE_SECONDS or states.get(uid)!='reserved_unpaid'): continue
        unit=next((u for u in data.get('units',[]) if u.get('id')==uid),None)
        if (not unit or unit.get('grade') not in ('A','B','C')
                or type(unit.get('grade_observed_at')) not in (int,float)
                or not 0<=now-unit['grade_observed_at']<=GRADE_FRESH_SECONDS): continue
        key=hashlib.sha256(rec['checkout_jwt'].encode()).hexdigest()
        if key in history and (history[key]['unit_id']!=uid or history[key]['record']!=rec):
            raise ValueError('Conflicting archived reservation')
        history.setdefault(key,{'unit_id':uid,'record':rec,'released_at':now})
        released.append(uid); del records[uid]
    if released:
        root=Path(root)
        durable_save(root/'.local/released-checkouts.json',history)
        durable_save(root/'state/shop/reservations.json',records)
    return released
