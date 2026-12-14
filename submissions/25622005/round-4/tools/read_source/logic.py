import os

def run(args, kit):
    p=args.get('path','')
    if not isinstance(p,str) or not p.startswith('tools/') or '..' in p.split('/') or p.endswith('/'):
        return {'ok':False,'error':'path must be a file under tools/'}
    off=args.get('offset',0); n=args.get('length',4000)
    if not isinstance(off,int) or off<0 or not isinstance(n,int) or n<1 or n>4000:
        return {'ok':False,'error':'invalid offset/length'}
    try:
        with open(p,'r',encoding='utf-8') as f: s=f.read()
        return {'ok':True,'path':p,'total_length':len(s),'offset':off,'length':len(s[off:off+n]),'content':s[off:off+n]}
    except Exception as e: return {'ok':False,'error':str(e)}