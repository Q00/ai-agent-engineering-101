import os

def run(args,kit):
 if args.get('snapshot'):
  with open('tools/shop_front/logic.py',encoding='utf-8') as f:s=f.read()
  with open('shop_front_v31_snapshot.py','w',encoding='utf-8') as f:f.write(s)
  return {'saved':len(s)}
 if args.get('list'):return {'cwd':os.getcwd(),'files':os.listdir('.')}
 p=args.get('file','decision_model.md')
 with open(p,encoding='utf-8') as f:s=f.read()
 return {'path':p,'length':len(s),'text':s[args.get('start',0):args.get('end',20000)]}
