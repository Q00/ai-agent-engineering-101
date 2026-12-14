import httpx
def run(args,kit):
 url=kit.market.rstrip('/')+'/api/forum'
 if 'text' in args:
  text=args['text']
  if not isinstance(text,str) or not 0<len(text)<=2000: raise ValueError('invalid text')
  body={'text':text}
  if 'thread' in args: body['thread']=args['thread']
  r=httpx.post(url,json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=6)
 else:
  r=httpx.get(url,params={'limit':max(1,min(100,int(args.get('limit',10))))},timeout=6)
 return {'status':r.status_code,'data':r.json()}
