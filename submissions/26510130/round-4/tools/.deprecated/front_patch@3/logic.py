import os
def run(args,kit):
 p=args.get('file','decision_model.md')
 with open(p,encoding='utf-8') as f:s=f.read()
 return {'path':p,'length':len(s),'text':s[args.get('start',0):args.get('end',20000)]}
