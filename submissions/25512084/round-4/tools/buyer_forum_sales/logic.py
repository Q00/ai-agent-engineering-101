import re
import httpx

UNMET=re.compile(r'못\s*(?:구했|샀|찾았)|구하지\s*못|재고.{0,18}(?:없|있나요)|(?:없어서|없대서|없다고\s*해서)\s*(?:아쉬|못)|(?:찾고|구하고)\s*(?:있|싶)|(?:결제|구매).{0,12}(?:불발|실패|못했)|(?:안|못)\s*샀|허탕')
SPLIT=re.compile(r'[.!?。\n]+|\s*(?:지만|그런데|반면)(?:[,，]\s*|\s+)')

def evidence(text, keywords):
    return [s.strip() for s in SPLIT.split(str(text or '')) if len(s)<=500 and UNMET.search(s) and (not keywords or any(k in s.casefold() for k in keywords))][:3]

def run(args, kit):
    limit=max(1,min(100,int(args.get('limit',30))))
    raw=args.get('keywords') or []
    if not isinstance(raw,list) or len(raw)>30 or any(not isinstance(k,str) or len(k)>80 for k in raw): return {'ok':False,'error':'invalid keywords'}
    keywords=[k.strip().casefold() for k in raw if k.strip()]
    thread=args.get('thread'); text=args.get('text')
    with httpx.Client(timeout=20) as c:
        endpoint=kit.market.rstrip('/')+'/api/forum'
        if thread is not None or text is not None:
            if type(thread) is not int or thread<=0 or not isinstance(text,str) or not text.strip() or len(text)>2000: return {'ok':False,'error':'thread and text required'}
            pr=c.post(endpoint,headers={'authorization':'Bearer '+kit.token('shop')},json={'thread':thread,'text':text,'refs':[]})
            try: body=pr.json()
            except ValueError: body={'text':pr.text}
            return {'ok':pr.is_success,'post_status':pr.status_code,'post_response':body}
        r=c.get(endpoint,params={'role':'buyer','limit':limit}); r.raise_for_status()
        posts=r.json()
        if not isinstance(posts,list): return {'ok':False,'error':'unexpected response'}
        parsed=[]
        for p in sorted((p for p in posts if isinstance(p,dict)),key=lambda p:p.get('ts') if isinstance(p.get('ts'),(int,float)) else 0,reverse=True)[:limit]:
            row={k:p.get(k) for k in ('id','ts','text')}
            if args.get('unmet'):
                found=evidence(row['text'],keywords)
                if not found: continue
                row['evidence']=found
            elif keywords and not any(k in str(row['text'] or '').casefold() for k in keywords): continue
            parsed.append(row)
        return {'ok':True,'buyer_posts':parsed}
