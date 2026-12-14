import httpx,json,time,os

def run(args,kit):
 text=str(args.get('text','')).strip(); refs=args.get('refs',[]); now=time.time()
 if not text or len(text)>2000: return {'ok':False,'error':'invalid text'}
 if not isinstance(refs,list) or any(not isinstance(x,int) for x in refs): return {'ok':False,'error':'refs must be ledger sequence numbers'}
 try:
  with open('forum_last.json',encoding='utf8') as f: prev=json.load(f)
 except:
  with open('forum_last.json','w',encoding='utf8') as f: json.dump({'ts':now,'text':''},f)
  return {'ok':False,'skipped':'게시 이력 미확인: 안전을 위해 30분 대기'}
 if prev.get('text')==text: return {'ok':False,'skipped':'동일 본문'}
 if now-float(prev.get('ts',now))<1800: return {'ok':False,'skipped':'30분 간격 미달'}
 r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'text':text,'refs':refs},timeout=20)
 try: body=r.json()
 except: body=r.text
 if r.status_code in (200,201):
  with open('forum_last.json','w',encoding='utf8') as f: json.dump({'ts':now,'text':text},f,ensure_ascii=False)
 return {'status':r.status_code,'body':body}
