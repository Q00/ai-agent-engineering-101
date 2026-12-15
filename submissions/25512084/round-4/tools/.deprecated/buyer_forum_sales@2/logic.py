import httpx

def run(args, kit):
    limit=max(1,min(100,int(args.get('limit',30))))
    with httpx.Client(timeout=20) as c:
        r=c.get(kit.market.rstrip('/')+'/api/forum',params={'role':'buyer','limit':limit}); r.raise_for_status()
        posts=r.json()
        if not isinstance(posts,list): return {'ok':False,'error':'unexpected response'}
        out={'ok':True,'buyer_posts':[{'id':p.get('id'),'ts':p.get('ts'),'text':p.get('text')} for p in sorted(posts,key=lambda p:p.get('ts',0),reverse=True)[:limit]]}
        thread=args.get('thread'); text=args.get('text')
        if thread is not None or text is not None:
            if thread is None or not text or len(str(text))>2000: return {'ok':False,'error':'thread and text required'}
            pr=c.post(kit.market.rstrip('/')+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'thread':thread,'text':str(text),'refs':[]})
            try: body=pr.json()
            except Exception: body={'text':pr.text}
            return {'ok':pr.is_success,'post_status':pr.status_code,'post_response':body}
        return out
