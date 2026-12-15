import httpx
def run(args,kit):
 op=args.get('op','read')
 if op=='read':
  q={}
  if args.get('since') is not None:q['since']=args['since']
  if args.get('limit') is not None:q['limit']=args['limit']
  with httpx.Client(base_url=kit.market,timeout=15) as c:
   r=c.get('/api/forum',params=q); r.raise_for_status(); return r.json()
 if op=='post':
  text=args.get('text')
  if not isinstance(text,str) or not text.strip() or len(text)>2000:return {'error':'invalid_text'}
  refs=args.get('refs',[])
  if not isinstance(refs,list) or len(refs)>10 or any(type(x) is not int or x<=0 or x>=2**53 for x in refs):return {'error':'invalid_refs'}
  if 'thread' in args and args['thread'] is not None and (type(args['thread']) is not int or args['thread']<=0):return {'error':'invalid_thread'}
  body={'text':text,'refs':refs}
  if args.get('thread') is not None:body['thread']=args['thread']
  headers={'Authorization':'Bearer '+kit.token('shop'),'Content-Type':'application/json'}
  with httpx.Client(base_url=kit.market,headers=headers,timeout=15) as c:
   r=c.post('/api/forum',json=body)
   if r.status_code==429:return {'status':429,'body':r.json() if r.content else {}}
   r.raise_for_status();return r.json()
 return {'error':'unsupported_op'}
