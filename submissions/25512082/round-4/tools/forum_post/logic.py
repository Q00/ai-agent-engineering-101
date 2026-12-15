import httpx
def run(args,kit):
 text=args['text']; body={'text':text};
 if args.get('thread'): body['thread']=args['thread']
 r=httpx.post(kit.market+'/api/forum',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); return {'status':r.status_code,'body':r.json()}
