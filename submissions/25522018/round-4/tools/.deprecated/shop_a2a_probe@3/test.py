def test(run,kit):
 import httpx
 old=httpx.post;seen=[]
 class R:
  status_code=200
  def json(self):return {'jsonrpc':'2.0','result':{}}
 def post(url,**kw):
  assert kw['headers']['A2A-Version']=='1.0'
  p=kw['json'];assert p['method']=='SendMessage' and p['params']['message']['role']=='ROLE_USER'
  seen.append(p['params']['message']['parts']);return R()
 httpx.post=post
 try:
  r=run({},kit);assert len(r['cases'])==3 and len(seen)==3
  assert 'text' in seen[0][0] and seen[1][0]['data']['quantity']==1 and len(seen[2])==2
 finally:httpx.post=old
