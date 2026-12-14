import json,os,time,httpx

def posted(key):
 try:
  for l in open('data/book.jsonl',encoding='utf-8'):
   z=json.loads(l)
   if z.get('type')=='forum_post' and z.get('key')==key:return True
 except:pass
 return False

def run(args,kit):
 text=str(args.get('text','')).strip(); key=str(args.get('key','greeting'))
 if not text or len(text)>2000:return {'ok':False,'error':'bad_text'}
 if posted(key):return {'ok':True,'skipped':'already_posted'}
 if kit.testing:return {'ok':True,'dry':True}
 body={'text':text}
 if args.get('thread'):body['thread']=args['thread']
 r=httpx.post(kit.market.rstrip('/')+'/api/forum',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
 try:j=r.json()
 except:j={'raw':r.text[:200]}
 if r.status_code!=200:return {'ok':False,'status':r.status_code,'body':j}
 os.makedirs('data',exist_ok=True)
 with open('data/book.jsonl','a',encoding='utf-8') as f:
  f.write(json.dumps({'type':'forum_post','key':key,'text':text,'ts':int(time.time()),'post':j},ensure_ascii=False)+'\n')
 return {'ok':True,'post':j}
