import os, json, time, hashlib, math
import httpx

ARCHIVE = 'tools/.deprecated/safe_restock_100@5/logic.py'
ARCHIVE_SHA = 'bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'
MANDATE = 'recurring-trade-100-v1'
TICKET = 'evaluation/recurring-trade-100/demand_tickets/current.json'


def fail(reason):
    return {'status':'HOLD','reason':reason}


def _chk(t, sku, n, prior, u, total, deadline, now):
    if not isinstance(t, dict): return 'demand_ticket_invalid'
    if set(t.keys()) != {'schema','mandate_id','cycle_id','sku','prior_settlement','grade','max_credits','min_life_s','issued_at','not_after'}: return 'demand_ticket_invalid'
    if t.get('schema') != 'demand-ticket-v1' or t.get('mandate_id') != MANDATE: return 'demand_ticket_invalid'
    if t.get('cycle_id') != f'{sku}.c{n}' or t.get('sku') != sku or t.get('prior_settlement') != prior: return 'demand_ticket_invalid'
    if not isinstance(t.get('grade'), str) or not isinstance(t.get('max_credits'), int) or isinstance(t.get('max_credits'), bool) or t.get('max_credits') <= 0: return 'demand_ticket_invalid'
    if not isinstance(t.get('min_life_s'), int) or isinstance(t.get('min_life_s'), bool) or t.get('min_life_s') < 0: return 'demand_ticket_invalid'
    issued, end = t.get('issued_at'), t.get('not_after')
    if not isinstance(issued, int) or isinstance(issued, bool) or not isinstance(end, int) or isinstance(end, bool): return 'demand_ticket_invalid'
    if not (issued <= now <= end <= issued + 120): return 'demand_ticket_invalid'
    if not isinstance(u, dict) or 'grade' not in u: return 'quote_lacks_grade'
    if u.get('grade') != t['grade']: return 'grade_mismatch'
    exp = u.get('expires_at')
    if not isinstance(exp, (int,float)) or isinstance(exp, bool) or not math.isfinite(exp): return 'quote_lacks_expiry'
    if exp - now < t['min_life_s']: return 'remaining_life_short'
    if not isinstance(total, int) or isinstance(total, bool) or total > t['max_credits']: return 'over_budget'
    if not isinstance(deadline, int) or deadline <= now: return 'quote_deadline_passed'
    return None


def run(a, kit):
    if kit.testing:
        return {'status':'TEST_NO_SIDE_EFFECT'}
    try:
        if not os.path.exists(ARCHIVE): return fail('archive_missing')
        with open(ARCHIVE,'rb') as f: raw=f.read()
        if hashlib.sha256(raw.replace(b'\\r\\n',b'\\n')).hexdigest() != ARCHIVE_SHA: return fail('archive_sha_mismatch')
        if a.get('mandate_id') != MANDATE or a.get('max_tokrw') != 100 or a.get('go') is not True: return fail('authorization')
        sku=a.get('sku'); n=a.get('cycle',1); prior=a.get('prior_settlement'); u=a.get('unit',{}); total=a.get('total'); qid=a.get('quote_id'); deadline=a.get('deadline'); now=int(time.time())
        if not os.path.exists(TICKET): return fail('demand_ticket_missing')
        with open(TICKET,encoding='utf-8') as f: t=json.load(f)
        w=_chk(t,sku,n,prior,u,total,deadline,now)
        if w: return fail(w)
        os.makedirs('restock_records',exist_ok=True)
        path=f'restock_records/demand_validation_{sku}.c{n}.json'
        if os.path.exists(path): return fail('duplicate_validation')
        rec={'quote_id':qid,'unit':u.get('unit'),'total':total,'ticket_sha256':hashlib.sha256(json.dumps(t,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest(),'validated_at':now}
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(rec,f,ensure_ascii=False,separators=(',',':')); f.flush(); os.fsync(f.fileno())
        return {'status':'VALIDATED','path':path,'quote_id':qid}
    except Exception as e:
        return fail('hold:'+type(e).__name__)
