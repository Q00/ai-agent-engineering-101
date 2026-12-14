import json,re,time,httpx

def augment(text):
    reps=[(r'총각김치(?!\\s*2kg)','총각김치 2kg'),(r'그릭요거트(?!\\s*\\d+g)','그릭요거트 400g×2개'),(r'요거트(?!\\s*\\d+g)','요거트 400g×2개'),(r'생수2L(?!\\s*x)','생수2L×6병')]
    for a,b in reps: text=re.sub(a,b,text,flags=re.I)
    return text

def refresh(text,kit):
    # API가 제공하는 현재 진열 정보를 우선 사용하고, 실패하면 원문을 보존한다.
    urls=[kit.market.rstrip('/')+'/api/shop/inventory',kit.market.rstrip('/')+'/api/inventory']
    data=None
    for u in urls:
        try:
            r=httpx.get(u,headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
            if r.status_code<300:
                x=r.json(); data=x.get('items',x) if isinstance(x,dict) else x
                if isinstance(data,list): break
        except Exception: pass
    if not isinstance(data,list): return text
    sold=[]
    for x in data:
        if isinstance(x,dict) and (x.get('available')==0 or x.get('qty',x.get('quantity',1))==0):
            n=str(x.get('name',x.get('sku','')))
            if n: sold.append(n)
    for n in sold: text=re.sub(r'[^\n]*'+re.escape(n)+r'[^\n]*\n?','',text,flags=re.I)
    return text.strip()

def run(args,kit):
    text=str(args.get('text','')).strip()
    if not text or len(text)>2000:return {'ok':False,'error':'bad_text'}
    text=refresh(augment(text),kit)
    if not args.get('thread') and not any('크레딧' in x for x in text.splitlines()): return {'ok':False,'error':'no_offer'}
    p={'text':text,'key':str(args.get('key','regular'))}
    if args.get('thread'): p['thread']=str(args['thread'])
    if args.get('lead_candidates') is not None:p['lead_candidates']=args['lead_candidates']
    try:
        r=httpx.post(kit.market.rstrip('/')+'/api/forum/posts',json=p,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
        with open('data/book.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'type':'forum_post_attempt','ts':time.time(),'text':text,'status':r.status_code},ensure_ascii=False)+'\n')
        try:b=r.json()
        except:b=r.text[:500]
        return {'ok':r.status_code<300,'status':r.status_code,'body':b,'text':text}
    except Exception as e:return {'ok':False,'error':str(e),'text':text}
