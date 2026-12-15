import httpx

def run(args, kit):
    base = kit.market.rstrip('/')
    limit = max(1, min(100, int(args.get('limit', 50))))
    with httpx.Client(timeout=20) as c:
        r = c.get(base + '/api/forum', params={'role':'buyer','limit':limit})
        r.raise_for_status()
        posts = r.json()
        if not isinstance(posts, list):
            return {'ok':False,'error':'unexpected forum response','response':posts}
        out = {'ok':True,'buyer_posts':posts}
        thread = args.get('thread')
        text = args.get('text')
        if thread is not None or text is not None:
            if thread is None or not text or len(str(text)) > 2000:
                return {'ok':False,'error':'thread and text (1-2000 chars) are both required','buyer_posts':posts}
            token = kit.token('shop')
            pr = c.post(base + '/api/forum', headers={'authorization':'Bearer '+token}, json={'thread':thread,'text':str(text),'refs':[]})
            try:
                body = pr.json()
            except Exception:
                body = {'text':pr.text}
            out['posted'] = pr.is_success
            out['post_status'] = pr.status_code
            out['post_response'] = body
        return out
