import re
def run(args,kit):
 p=str(args.get('path',''))
 if not re.fullmatch(r'[A-Za-z0-9_]+/(logic\.py|test\.py|permission\.yml)',p):return {'ok':False,'reason':'path는 <폴더>/logic.py, test.py, permission.yml 중 하나'}
 if kit.testing and 'test_text' in args:t=args['test_text']
 else:
  try:
   with open('drafts/'+p,encoding='utf-8') as f:t=f.read()
  except FileNotFoundError:return {'ok':False,'reason':'not_found'}
 s=max(0,int(args.get('start',0) or 0));c=min(4500,max(1,int(args.get('count',4500) or 4500)))
 return {'ok':True,'path':p,'length':len(t),'start':s,'text':t[s:s+c],'more':s+c<len(t)}
