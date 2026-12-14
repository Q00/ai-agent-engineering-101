import json,re,time,httpx

def augment(text):
    reps=[(r'총각김치(?!\\s*2kg)','총각김치 2kg'),(r'그릭요거트(?!\\s*\\d+g)','그릭요거트 400g×2개'),(r'요거트(?!\\s*\\d+g)','요거트 400g×2개'),(r'생수2L(?!\\s*x)','생수2L×6병')]
    for a,b in reps:text=re.sub(a,b,text,flags=re.I)
    return text

def inventory(kit):
    for path in ['/api/shop/inventory','/api/inventory']:
        try:
            r=httpx.get(kit.market.rstrip('/')+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
            if r.status_code<300:
                x=r.json(); x=x.get('items',x) if isinstance(x,dict) else x
                if isinstance(x,list): return x
        except Exception: pass
    return []

def refresh(text,kit):
    items=inventory(kit); out=text
    for x in items:
        if not isinstance(x,dict): continue
        n=str(x.get('name',x.get('sku',''))); q=x.get('available',x.get('qty',x.get('quantity',0)))
        try:q=int(q)
        except:continue
        if n and q<=0: out=re.sub(r'[^\n]*'+re.escape(n)+r'[^\n]*\n?','',out,flags=re.I)
        elif n and q>0 and n in out and '판매 가능' not in out:
            out=out.replace(n,n+' · 판매 가능 '+str(q)+'개',1)
    return out.strip()

def run(args,kit):
    text=str(args.get('text','')).strip()
    if not text or len(text)>2000:return {'ok':False,'error':'bad_text'}
    text=refresh(augment(text),kit)
    if not args.get('thread') and not any('크레딧' in x for x in text.splitlines()):return {'ok':False,'error':'no_offer'}
    p={'text':text,'key':str(args.get('key','regular'))}
    if args.get('thread'):p['thread']=str(args['thread'])
    if args.get('lead_candidates') is not None:p['lead_candidates']=args['lead_candidates']
    try:
        r=httpx.post(kit.market.rstrip('/')+'/api/forum/posts',json=p,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
        with open('data/book.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'type':'forum_post_attempt','ts':time.time(),'text':text,'status':r.status_code},ensure_ascii=False)+'\n')
        try:b=r.json()
        except:b=r.text[:500]
        return {'ok':r.status_code<300,'status':r.status_code,'body':b,'text':text}
    except Exception as e:return {'ok':False,'error':str(e),'text':text}
