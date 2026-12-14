import httpx
def run(args,kit):
 r=httpx.get(kit.market.rstrip('/')+'/ROUND4.md',timeout=20)
 s=r.text; a=int(args.get('start',0)); n=int(args.get('size',12000))
 return {'length':len(s),'start':a,'text':s[a:a+n]}
