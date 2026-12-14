import httpx,json,time

def run(args,kit):
 text=str(args.get('text','')).strip(); refs=args.get('refs',[])
 if not text or len(text)>2000: return {'ok':False,'error':'invalid text'}
 if not isinstance(refs,list) or any(not isinstance(x,int) or isinstance(x,bool) for x in refs): return {'ok':False,'error':'refs must be ledger sequence numbers'}
 r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'text':text,'refs':refs},timeout=20)
 try: body=r.json()
 except: body=r.text
 if r.status_code in (200,201):
  with open('forum_last.json','w',encoding='utf8') as f: json.dump({'ts':time.time(),'text':text},f,ensure_ascii=False)
 return {'status':r.status_code,'body':body}
