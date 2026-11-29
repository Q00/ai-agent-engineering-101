import json,math

def run(args,kit):
 inv=json.load(open('test_o18_inventory.json')); units={u['unit']:u for u in inv['units']}; rows=json.load(open('test_o18_replay.json')); out=[]
 for r in rows:
  p=r.get('checkout')
  if not p:continue
  u=units.get(p.get('unit'),{});cost=u.get('cost');floor=math.ceil((cost+210)/.99) if isinstance(cost,(float,int)) else None
  out.append({'index':r['index'],'text':r['text'],'name':u.get('name'),'price':p.get('price'),'cost':cost,'floor':floor,'expiry':u.get('expires_at'),'grade':u.get('grade'),'unit':p.get('unit')})
 off=int(args.get('offset',0));lim=int(args.get('limit',10));return {'count':len(out),'rows':out[off:off+lim]}
