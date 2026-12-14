import json, os
def run(args,kit):
 topic=args.get('topic')
 if not topic:return {'error':'topic required'}
 path='owner_policy.json'
 try:
  with open(path,encoding='utf8') as f: data=json.load(f)
 except FileNotFoundError:return {'error':'policy file not found'}
 if not isinstance(data,list):return {'error':'policy is not a list'}
 old=len(data); data=[x for x in data if not (isinstance(x,dict) and x.get('topic')==topic)]
 with open(path,'w',encoding='utf8') as f: json.dump(data,f,ensure_ascii=False,indent=2)
 return {'removed':old-len(data),'policy':data}