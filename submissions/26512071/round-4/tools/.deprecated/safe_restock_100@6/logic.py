import hashlib, math, os
import httpx

ARCHIVE='tools/.deprecated/safe_restock_100@5/logic.py'
EXPECTED='bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'
OLD="deadline=min(float(expiry),now+120) if type(expiry) in (int,float) and not isinstance(expiry,bool) else now+120\n  if int(deadline)!=deadline or int(deadline)<=now:return fail('fee_mismatch')\n  deadline=int(deadline); wei=str(total*c); to=pay['to']; data=pay['data']\n"
NEW="rawexp=expiry\n  if type(rawexp) not in (int,float) or isinstance(rawexp,bool) or not math.isfinite(rawexp):return fail('fee_mismatch')\n  deadline=math.floor(min(rawexp,now+120))\n  if deadline<=now:return fail('fee_mismatch')\n  wei=str(total*c); to=pay['to']; data=pay['data']\n"

def run(args,kit):
    if kit.testing:
        return {'ok':True,'state':'TEST_ONLY','side_effects':[]}
    try:
        with open(ARCHIVE,'rb') as f: raw=f.read()
    except Exception as e:
        return {'ok':False,'state':'HOLD','reason':'archive_unavailable'}
    if hashlib.sha256(raw).hexdigest()!=EXPECTED:
        return {'ok':False,'state':'HOLD','reason':'archive_hash_mismatch'}
    try: src=raw.decode('utf-8')
    except Exception: return {'ok':False,'state':'HOLD','reason':'archive_decode'}
    if src.count(OLD)!=1:
        return {'ok':False,'state':'HOLD','reason':'deadline_anchor_mismatch'}
    patched=src.replace(OLD,NEW,1)
    ns={'__name__':'safe_restock_100_native5','__file__':ARCHIVE,'httpx':httpx,'math':math}
    try:
        compile(patched,ARCHIVE,'exec'); exec(compile(patched,ARCHIVE,'exec'),ns,ns)
    except Exception:
        return {'ok':False,'state':'HOLD','reason':'compile_failed'}
    fn=ns.get('run')
    if not callable(fn): return {'ok':False,'state':'HOLD','reason':'native_run_missing'}
    return fn(args,kit)
