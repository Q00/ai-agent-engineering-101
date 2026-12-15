import httpx

def run(args,kit):
 body={'text':args['text']}
 if args.get('thread') is not None: body['thread']=args['thread']
 r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json=body,timeout=20)
 return {'status':r.status_code,'body':r.text}
