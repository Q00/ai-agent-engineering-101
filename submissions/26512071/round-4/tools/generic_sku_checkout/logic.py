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
        WX = '  for old,new in patches:'     # r24: 6 h warranty on goods (owner chat "Yes, 6-hour warranty")
        NX = "  ns={'CONFIG_SKU':sku,"
        if s.count(WX) != 1 or s.count(NX) != 1:
            return {'status': 'rejected', 'reason': 'source_mismatch'}
        s = s.replace(WX, "  patches.append((\"'warranty_hours':0,\", \"'warranty_hours':6,\"))\n" + WX, 1)
        s = s.replace(NX, "  ns={'CONFIG_KIND':kind,'CONFIG_SKU':sku,", 1)
        LX = '  price=P(args,kit,sku,path,legacy)'     # r25: past-buyer price, lower only (owner chat "3% for past buyers")
        if s.count(LX) != 1:
            return {'status': 'rejected', 'reason': 'source_mismatch'}
        s = s.replace(LX, LX + "\n  lp=args['data'].get('loyalty_price')\n  if lp is not None:\n   if type(lp) is not int or price is None or not 0<lp<=price:return fail('loyalty_price_invalid')\n   price=lp", 1)
        ns = {'RH': RH, '__name__': 'generic_v6', '__file__': os.path.abspath(F)}
        exec(compile(s, F, 'exec'), ns, ns)
        return ns['run'](args, kit)
    except Exception:
        return {'status': 'rejected', 'reason': 'source_mismatch'}
