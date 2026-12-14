import httpx,json,time

def run(args,kit):
 text=str(args.get('text','')).strip(); refs=args.get('refs',[]); thread=args.get('thread')
 if not text or len(text)>2000:return {'ok':False,'error':'invalid text'}
 if not isinstance(refs,list) or any(not isinstance(x,int) or isinstance(x,bool) for x in refs):return {'ok':False,'error':'refs must be ledger sequence numbers'}
 if thread is not None and (not isinstance(thread,(str,int)) or isinstance(thread,bool) or not str(thread).strip()):return {'ok':False,'error':'invalid thread'}
 payload={'text':text,'refs':refs}
 if thread is not None:payload['thread']=thread
 r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json=payload,timeout=20)
 try:body=r.json()
 except:body=r.text
 if r.status_code in (200,201):
  with open('forum_last.json','w',encoding='utf8') as f:json.dump({'ts':time.time(),'text':text,'thread':thread,'body':body},f,ensure_ascii=False)
 return {'status':r.status_code,'body':body}
