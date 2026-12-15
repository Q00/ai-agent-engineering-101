import hashlib, math
import httpx
ARCHIVE='tools/.deprecated/safe_restock_100@5/logic.py'
EXPECTED='bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'
HELPER='conditional_restock.py'
HELPER_SHA='54f3c228bdb92f76314dd4df91f02bf5fa5b2b786f3e4c70af1cb2b0d1beb97a'
OLD="deadline=min(float(expiry),now+120) if type(expiry) in (int,float) and not isinstance(expiry,bool) else now+120\n  if int(deadline)!=deadline or int(deadline)<=now:return fail('fee_mismatch')\n  deadline=int(deadline); wei=str(total*c); to=pay['to']; data=pay['data']\n"
NEW="if type(rawexp) not in (int,float) or isinstance(rawexp,bool) or not math.isfinite(rawexp):return fail('fee_mismatch')\n  deadline=math.floor(min(rawexp,now+120))\n  if deadline<=now:return fail('fee_mismatch')\n  wei=str(total*c); to=pay['to']; data=pay['data']\n"
A=" if a.get('mandate_id')!=M or a.get('max_tokrw')!=100 or a.get('go') is not True:return fail('authorization')\n"
B=" w=_gate(sku,N,prior,er,u,total,qid,deadline)\n if w:return fail(w)\n"
def run(args,kit):
    if kit.testing:return {'ok':True,'state':'TEST_ONLY','side_effects':[]}
    try:
        with open(ARCHIVE,'rb') as f: raw=f.read()
    except Exception:return {'ok':False,'state':'HOLD','reason':'archive_unavailable'}
    if hashlib.sha256(raw).hexdigest()!=EXPECTED:return {'ok':False,'state':'HOLD','reason':'archive_hash_mismatch'}
    try: src=raw.decode('utf-8').replace('\r\n','\n')
    except Exception:return {'ok':False,'state':'HOLD','reason':'archive_decode'}
    if src.count(OLD)!=1:return {'ok':False,'state':'HOLD','reason':'deadline_anchor_mismatch'}
    try:
        with open(HELPER,'rb') as f: hraw=f.read()
    except Exception:return {'ok':False,'state':'HOLD','reason':'helper_unavailable'}
    if hashlib.sha256(hraw).hexdigest()!=HELPER_SHA:return {'ok':False,'state':'HOLD','reason':'helper_hash_mismatch'}
    try:
        hsrc=hraw.decode('utf-8').replace('\r\n','\n')
        hns={'__name__':'conditional_restock','__file__':HELPER,'httpx':httpx,'math':math}
        exec(compile(hsrc,HELPER,'exec'),hns,hns)
        _gate=hns.get('native_quote_gate')
        if not callable(_gate):return {'ok':False,'state':'HOLD','reason':'helper_gate_missing'}
    except Exception:return {'ok':False,'state':'HOLD','reason':'helper_compile_failed'}
    if src.count(A)!=1:return {'ok':False,'state':'HOLD','reason':'preintent_anchor_mismatch'}
    try:
        ns={'__name__':'safe_restock_100_native5','__file__':ARCHIVE,'httpx':httpx,'math':math,'_gate':_gate}
        patched=src.replace(OLD,NEW,1).replace(A,A+B,1)
        exec(compile(patched,ARCHIVE,'exec'),ns,ns)
    except Exception:return {'ok':False,'state':'HOLD','reason':'compile_failed'}
    fn=ns.get('run')
    if not callable(fn):return {'ok':False,'state':'HOLD','reason':'native_run_missing'}
    return fn(args,kit)
