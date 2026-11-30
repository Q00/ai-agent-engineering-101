import json,time,fcntl,os
from pathlib import Path
def run(args,kit):
 p='test_release_locks.json' if kit.testing else 'checkout_locks.json'
 if args.get('evidence')!='ledger_no_settle_wallet_no_rise': return {'error':'evidence required'}
 with open(p,'r+',encoding='utf8') as f:
  fcntl.flock(f,fcntl.LOCK_EX); locks=json.load(f); u=args['unit']; expected=[args['checkout'],args['issued']]
  if locks.get(u)!=expected:return {'removed':False,'reason':'changed'}
  if time.time()-args['issued']<10800:return {'removed':False,'reason':'not expired'}
  del locks[u]; f.seek(0); json.dump(locks,f,ensure_ascii=False); f.truncate(); f.flush(); os.fsync(f.fileno()); return {'removed':True,'unit':u,'checkout':expected[0]}
