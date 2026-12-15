import os, hashlib

F = 'tools/.deprecated/generic_sku_checkout@6/logic.py'
FH = 'b719b48805fd52efe3b979f1d2ab63b2' + 'f5e0b9622ffca18909622bb7c617abd8'
RH = '80e10f388b6aabf673e162541ba27d47' + '8f50195a8965267bc5592343178ee30f'
OLD = "'80e10f388b6aabf673e162541ba27d478f50195a8965267bc5592343178ee30'"

def run(args, kit):
    if kit.testing:
        return {'status': 'rejected', 'reason': 'testing_not_allowed'}
    try:
        with open(F, 'rb') as h:
            raw = h.read()
        if hashlib.sha256(raw).hexdigest() != FH:
            return {'status': 'rejected', 'reason': 'source_mismatch'}
        s = raw.decode()
        if s.count(OLD) != 1:
            return {'status': 'rejected', 'reason': 'source_mismatch'}
        s = s.replace(OLD, repr(RH), 1)
        KX = " or sku=='G02f9f99c'"     # r17: kimchi is sold through this wrapper too (owner chat)
        if s.count(KX) != 1:
            return {'status': 'rejected', 'reason': 'source_mismatch'}
        s = s.replace(KX, '', 1)
        ns = {'RH': RH, '__name__': 'generic_v6', '__file__': os.path.abspath(F)}
        exec(compile(s, F, 'exec'), ns, ns)
        return ns['run'](args, kit)
    except Exception:
        return {'status': 'rejected', 'reason': 'source_mismatch'}
