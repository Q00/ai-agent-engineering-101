import httpx

def run(args, kit):
    paths=args.get('paths') or [args.get('path','/.well-known/agent-card.json')]
    out={}
    with httpx.Client(timeout=20, follow_redirects=True) as c:
        for p in paths:
            if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'):
                raise ValueError('invalid path')
            r=c.get(kit.market.rstrip('/')+p)
            try: body=r.json()
            except Exception: body=r.text
            if isinstance(body,str) and args.get('terms'):
                lines=body.splitlines(); indices=set()
                for i,line in enumerate(lines):
                    if any(t.lower() in line.lower() for t in args['terms']): indices.update(range(max(0,i-3),min(len(lines),i+5)))
                body='\n'.join(str(i+1)+': '+lines[i] for i in sorted(indices))
            out[p]={'status':r.status_code,'body':body}
    return out