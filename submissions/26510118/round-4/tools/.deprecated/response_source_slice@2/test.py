def test(run,k):
 import base64,hashlib,zlib
 try:run({'part':'../logic'},k)
 except ValueError:pass
 else:assert False
 for p in ('logic','test'):
  a=run({'part':p,'packed':True},k);assert a['ok'],a
  s=a['text'];h=a['sha256']
  while a['next_offset'] is not None:
   a=run({'part':p,'packed':True,'offset':a['next_offset']},k);assert a['sha256']==h;s+=a['text']
  b=zlib.decompress(base64.b64decode(s));assert hashlib.sha256(b).hexdigest()==h and b'def ' in b
