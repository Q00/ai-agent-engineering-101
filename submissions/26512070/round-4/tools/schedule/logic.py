import json,os

def run(args,kit):
 if args.get('op')=='inspect':
  try:
   with open('schedule.json',encoding='utf-8') as f:return json.load(f)
  except FileNotFoundError:return {'tools':[]}
 tools=args.get('tools') or []
 if not isinstance(tools,list) or len(tools)>6: return {'ok':False,'error':'invalid tools'}
 clean=[]
 for x in tools:
  if not isinstance(x,dict) or not isinstance(x.get('tool'),str): return {'ok':False,'error':'invalid entry'}
  every=int(x.get('every',300))
  if every<60 or every>3600:return {'ok':False,'error':'interval'}
  clean.append({'tool':x['tool'],'every':every,'args':x.get('args') or {}})
 with open('schedule.json','w',encoding='utf-8') as f: json.dump({'tools':clean},f,ensure_ascii=False)
 return {'ok':True,'tools':clean}
