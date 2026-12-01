import os

def run(args,kit):
 root='tools'; out=[]
 for base,dirs,files in os.walk(root):
  if 'shop_front' in base and ('logic.py' in files or 'test.py' in files): out.append(base)
 path=args.get('file')
 if path:
  p=os.path.join(out[-1],path)
  with open(p,encoding='utf-8') as f: s=f.read()
  return {'path':p,'length':len(s),'text':s[args.get('start',0):args.get('end',10000)]}
 return {'dirs':out}
