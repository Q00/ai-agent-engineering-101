import json,time
try:
 import fcntl
except ImportError:
 fcntl=None
 import msvcrt

def run(args,kit):
 with open('shop_front.lock','a+b') as lock:
  if fcntl:fcntl.flock(lock,fcntl.LOCK_EX)
  else:
   lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_LOCK,1)
  try:
   with open('shop_front_reservations.json',encoding='utf-8') as f:r=json.load(f)
  except FileNotFoundError:r={}
  removed={}
  for k in args.get('units',[]):
   k=str(k)
   if k in r:removed[k]=r.pop(k)
  if removed:
   with open('shop_front_reservations.json','w',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False)
  return {'now':time.time(),'reservations':r,'removed':removed}
