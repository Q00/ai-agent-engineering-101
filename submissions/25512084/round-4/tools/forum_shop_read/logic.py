import httpx

def run(args,kit):
 r=httpx.get(kit.market.rstrip('/')+'/api/forum',params={'role':'shop','limit':max(1,min(100,int(args.get('limit',100))))},timeout=15); r.raise_for_status(); p=r.json(); p=p if isinstance(p,list) else p.get('posts',[])
 if args.get('id') is not None:p=[x for x in p if x.get('id')==int(args['id'])]
 if args.get('author'):p=[x for x in p if str(args['author']).lower() in str(x).lower()]
 return {'posts':p}
