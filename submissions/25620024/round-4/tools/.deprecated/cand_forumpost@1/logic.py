import json,re,time,httpx

def augment(text):
    reps=[
      (r'총각김치(?!\s*2kg)', '총각김치 2kg'),
      (r'취나물(?!\s*\d+g)', '취나물'),
      (r'그릭요거트(?!\s*\d+g)', '그릭요거트 400g×2개'),
      (r'요거트(?!\s*\d+g)', '요거트 400g×2개'),
      (r'쌀5kg(?!\s*/)', '쌀5kg'),
      (r'생수2L(?!\s*x)', '생수2L×6병'),
    ]
    out=text
    for a,b in reps: out=re.sub(a,b,out,flags=re.I)
    return out

def run(args,kit):
    text=str(args.get('text','')).strip()
    if not text or len(text)>2000:return {'ok':False,'error':'bad_text'}
    thread=str(args.get('thread',''))
    text=augment(text)
    if not thread:
        # Do not create a post with no priced offer.
        if not any('크레딧' in x for x in text.splitlines()):
            return {'ok':False,'error':'no_offer'}
    payload={'text':text,'key':str(args.get('key','regular'))}
    if thread: payload['thread']=thread
    if args.get('lead_candidates') is not None: payload['lead_candidates']=args['lead_candidates']
    try:
        r=httpx.post(kit.market.rstrip('/')+'/api/forum/posts',json=payload,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
        ok=r.status_code<300
        try: body=r.json()
        except: body=r.text[:500]
        with open('data/book.jsonl','a',encoding='utf-8') as f:
            f.write(json.dumps({'type':'forum_post_attempt','ts':time.time(),'text':text,'status':r.status_code},ensure_ascii=False)+'\n')
        return {'ok':ok,'status':r.status_code,'body':body,'text':text}
    except Exception as e:return {'ok':False,'error':str(e),'text':text}
