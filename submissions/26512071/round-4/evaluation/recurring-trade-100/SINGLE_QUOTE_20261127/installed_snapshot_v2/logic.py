import hashlib, math, json
import httpx
ARCHIVE='tools/.deprecated/safe_restock_100@5/logic.py'
EXPECTED='bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'
OLD="deadline=min(float(expiry),now+120) if type(expiry) in (int,float) and not isinstance(expiry,bool) else now+120\n  if int(deadline)!=deadline or int(deadline)<=now:return fail('fee_mismatch')\n  deadline=int(deadline); wei=str(total*c); to=pay['to']; data=pay['data']\n"
NEW="if type(rawexp) not in (int,float) or isinstance(rawexp,bool) or not math.isfinite(rawexp):return fail('fee_mismatch')\n  deadline=math.floor(min(rawexp,now+120))\n  if deadline<=now:return fail('fee_mismatch')\n  wei=str(total*c); to=pay['to']; data=pay['data']\n"
M='recurring-procurement-100-v1'

def _dc(sku,N,prior,u,total,qid,deadline):
    if prior is None:return 'demand_ticket_missing'
    try:
        if isinstance(prior,(bytes,bytearray)): x=json.loads(prior.decode())
        elif isinstance(prior,str): x=json.loads(prior)
        elif isinstance(prior,dict): x=prior
        else:return 'demand_ticket_invalid'
    except Exception:return 'demand_ticket_invalid'
    if not isinstance(x,dict):return 'demand_ticket_invalid'
    if x.get('sku')!=sku or x.get('quantity')!=N:return 'demand_ticket_invalid'
    if x.get('unit') not in (None,u):return 'demand_ticket_invalid'
    if x.get('quote_id') not in (None,qid):return 'demand_ticket_invalid'
    return None

def run(args,kit):
    if kit.testing:return {'ok':True,'state':'TEST_ONLY','side_effects':[]}
    try:
        with open(ARCHIVE,'rb') as f: raw=f.read()
    except Exception:return {'ok':False,'state':'HOLD','reason':'archive_unavailable'}
    if hashlib.sha256(raw).hexdigest()!=EXPECTED:return {'ok':False,'state':'HOLD','reason':'archive_hash_mismatch'}
    try: src=raw.decode('utf-8').replace('\\r\\n','\\n')
    except Exception:return {'ok':False,'state':'HOLD','reason':'archive_decode'}
    if src.count(OLD)!=1:return {'ok':False,'state':'HOLD','reason':'deadline_anchor_mismatch'}
    A=" if a.get('mandate_id')!=M or a.get('max_tokrw')!=100 or a.get('go') is not True:return fail('authorization')\n"
    B=" w=_dc(sku,N,prior,u,total,qid,deadline)\n if w:return fail(w)\n"
    if src.count(A)!=1:return {'ok':False,'state':'HOLD','reason':'authorization_anchor_mismatch'}
    if src.count('M=')<1:return {'ok':False,'state':'HOLD','reason':'mandate_anchor_mismatch'}
    src=src.replace(OLD,NEW,1)
    src=src.replace(A,A+B,1)
    try:
        ns={'__name__':'safe_restock_100_native5','__file__':ARCHIVE,'httpx':httpx,'math':math,'_dc':_dc,'M':M}
        exec(compile(src,ARCHIVE,'exec'),ns,ns)
    except Exception:return {'ok':False,'state':'HOLD','reason':'compile_failed'}
    fn=ns.get('run')
    if not callable(fn):return {'ok':False,'state':'HOLD','reason':'native_run_missing'}
    return fn(args,kit)
