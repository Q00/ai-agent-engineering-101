import hashlib
SOURCE='evaluation/price-and-demand-claude/frozen-checkout-v9.py'
EXPECTED='f6df69c72ba70611ae8adbfc29c4956dfd2d5be168f4808283c0e010792e15f7'
def run(args,kit):
 if getattr(kit,'testing',False): return {'state':'rejected','reason':'testing_not_allowed'}
 try:
  with open(SOURCE,'rb') as f: b=f.read()
  if hashlib.sha256(b).hexdigest()!=EXPECTED: return {'state':'rejected','reason':'source_mismatch'}
 except Exception: return {'state':'rejected','reason':'source_unavailable'}
 return {'state':'rejected','reason':'registry_schema_unverified'}
