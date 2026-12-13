import json,re
from urllib.parse import quote
import httpx
B='https://market.ourolabs.ai';R='https://api.github.com/repos/Q00/agent-market';E='https://explorer-testnet.maroo.io';ADDR='0x2df8766BaC5cB2f82e7AA90553902C67a7e2080B'
C='directory orders clearing wholesale forum board bank model'.split();S=re.compile(r'market/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.py')
def lookup(a,c):
 e,o,w=a.get('entity','directory'),a.get('offset',0),a.get('find');accept='application/json'
 if e not in C+['chain','docs','source_tree','source','explorer'] or type(o)!=int or o<0 or (w is not None and (not isinstance(w,str) or not 1<=len(w.strip())<=100)):return {'ok':False,'error':'invalid_arguments'}
 if e in C:u=B+('' if e=='directory' else '/entities/'+e)+'/.well-known/agent-card.json'
 elif e=='chain':u=B+'/api/chain'
 elif e=='explorer':u=E+'/api/v2/addresses/'+ADDR+'/transactions?filter=to'
 elif e=='docs':u=B+'/ROUND4.md';accept='text/plain, text/markdown'
 elif e=='source_tree':u=R+'/git/trees/HEAD?recursive=1';accept='application/vnd.github+json'
 else:
  p=a.get('path');accept='application/vnd.github.raw+json'
  if not isinstance(p,str) or len(p)>200 or not S.fullmatch(p):return {'ok':False,'error':'invalid_source_path'}
  u=R+'/contents/'+quote(p)
 try:
  with c.stream('GET',u,headers={'Accept':accept,'Accept-Encoding':'identity','User-Agent':'kiro-market-doc-reader'}) as r:
   if r.status_code!=200:return dict(ok=False,error='http_error',status=r.status_code)
   if r.headers.get('content-encoding','identity').lower()!='identity':return dict(ok=False,error='unexpected_encoding')
   d=bytearray()
   for s in r.iter_bytes():
    if len(d)+len(s)>1048576:return dict(ok=False,error='document_too_large')
    d.extend(s)
  if e=='explorer':
   x=json.loads(d)
   if not isinstance(x.get('items'),list) or 'next_page_params' not in x:raise ValueError()
   items=x['items'];mismatch=sum(1 for t in items if ((t.get('to') or {}).get('hash') or '').lower()!=ADDR.lower())
   blocks=[t['block_number'] for t in items if type(t.get('block_number')) is int]
   return dict(ok=True,entity=e,observed_items=len(items),recipient_mismatches=mismatch,next_page=bool(x['next_page_params']),block_min=min(blocks,default=None),block_max=max(blocks,default=None))
  if e in C+['chain']:
   x=json.loads(d)
   if not isinstance(x,dict):raise ValueError()
   t=json.dumps(x,ensure_ascii=False,indent=2)
  elif e=='source_tree':
   x=json.loads(d);t='\n'.join(sorted(p for y in x['tree'] if y.get('type')=='blob' and isinstance(p:=y.get('path'),str) and S.fullmatch(p)))
   if x.get('truncated'):t+='\n[GitHub tree truncated]'
  else:t=d.decode('utf-8-sig')
 except httpx.RequestError:return dict(ok=False,error='connection_failed')
 except (ValueError,TypeError,KeyError,AttributeError,RecursionError):return dict(ok=False,error='invalid_document')
 z=dict(ok=True,entity=e,length=len(t))
 if w is not None:
  m=re.compile(re.escape(w.strip()),re.I).search(t,o) if o<=len(t) else None
  if m is None:return dict(z,found=False,text='',next_offset=None)
  i,j=max(0,m.start()-520),min(len(t),m.end()+1000)
  while len(json.dumps(t[i:j],ensure_ascii=True))>4500:i,j=m.start()-(m.start()-i)*3//4,m.end()+(j-m.end())*3//4
  return dict(z,found=True,match_offset=m.start(),offset=i,text=t[i:j],next_offset=m.end() if m.end()<len(t) else None)
 j=min(len(t),o+4100)
 while j>o and len(json.dumps(t[o:j],ensure_ascii=True))>5100:j=o+max(1,(j-o)*3//4)
 return dict(z,offset=o,text=t[o:j],next_offset=j if j<len(t) else None)
def run(a,k):
 with httpx.Client(timeout=8,trust_env=False,follow_redirects=False) as c:return lookup(a,c)