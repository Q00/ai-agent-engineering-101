def test(run,kit):
 import os
 os.makedirs('data',exist_ok=True)
 p='data/merchant_v59.py'
 old=open(p,encoding='utf8').read() if os.path.exists(p) else None
 try:
  open(p,'w',encoding='utf8').write("CAP={'g02f9f99c':8400}")
  assert run({'price':6400},kit)['updated']
  assert "'g02f9f99c':6400" in open(p,encoding='utf8').read()
  try: run({'price':1},kit); assert False
  except ValueError: pass
 finally:
  if old is None: os.remove(p)
  else: open(p,'w',encoding='utf8').write(old)
