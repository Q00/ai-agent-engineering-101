import json,time,fcntl,httpx
from pathlib import Path
core={}
exec(Path('discount-regression-snapshot/v2-logic.py').read_text(encoding='utf-8'),core)
MARKER={'enabled':True,'version':3,'units':['u-da07b5d120c1','u-f45dafccf102']}

def load(path):
 with open(path,encoding='utf-8') as f:return json.load(f)

def remote(kit,path,auth=False):
 headers={'authorization':'Bearer '+kit.token('shop')} if auth else {}
 r=httpx.get(kit.market+path,headers=headers,timeout=20);r.raise_for_status();return r.json()

def execute(a,kit,loader,lock,fetch,clock,issue):
 try:
  marker=loader('expiry-live-approved.json')
  if type(marker) is not dict or set(marker)!=set(MARKER) or type(marker.get('enabled')) is not bool or marker!=MARKER or type(marker.get('version')) is not int:return {'error':'operational review required'}
  with lock():
   offers=loader('offers.json');archive=loader('offers.archive.json');evidence=loader('expiry-cost-evidence.json')
   if type(offers) is not dict or any(type(k) is not str or type(v) is not int for k,v in offers.items()):return {'error':'offers schema'}
   if type(archive) is not dict or any(type(k) is not str or type(v) is not dict for k,v in archive.items()):return {'error':'archive schema'}
   chain=fetch(kit,'/api/chain',False);inv=fetch(kit,'/api/inventory',True)
   return issue(a,kit,inv,offers,archive,evidence,chain,clock(),True)
 except Exception as e:return {'error':'state or verification unavailable','detail':type(e).__name__}

class Lock:
 def __enter__(self):
  self.f=open('offers.json.lock','a+',encoding='utf-8');fcntl.flock(self.f.fileno(),fcntl.LOCK_EX);return self
 def __exit__(self,*exc):
  try:fcntl.flock(self.f.fileno(),fcntl.LOCK_UN)
  finally:self.f.close()

def run(args,kit):
 return execute(args,kit,load,Lock,remote,time.time,core['issue'])
