import os,json
def test(run,kit):
 p='data/merchant_v59.py';os.makedirs('data',exist_ok=True)
 existed=os.path.exists(p);old=open(p,'rb').read() if existed else None
 try:
  with open(p,'w') as f:f.write('import httpx,re,time,uuid,datetime\ndef log(x):\n return json.dumps(x)\n')
  assert run({},kit)['status']=='fixed'
  ns={};exec(open(p).read(),ns);assert json.loads(ns['log']({'한글':1}))=={'한글':1}
  assert run({},kit)['status']=='already_fixed'
  with open(p,'w') as f:f.write('unexpected')
  assert not run({},kit)['ok'] and open(p).read()=='unexpected'
 finally:
  if existed:
   with open(p,'wb') as f:f.write(old)
  elif os.path.exists(p):os.remove(p)
