import json,re

def run(args,kit):
 terms=args.get('terms',['쌀','백미','두부','둥굴레차','보리차']); out=[]
 with open('logs/talk.jsonl',encoding='utf8') as f:
  for line in f:
   try:r=json.loads(line)
   except:continue
   text=str(r.get('text','')); reply=str(r.get('reply',''))
   if any(t in text for t in terms):
    clean=lambda s:re.sub(r'eyJ[\w-]+\.[\w-]+\.[\w-]+|0x[a-fA-F0-9]{40,}','[redacted]',s)[:800]
    out.append({'ts':r.get('ts'),'text':clean(text),'reply':clean(reply)})
 return {'total':len(out),'records':out[-max(1,min(50,int(args.get('limit',30)))):]}
