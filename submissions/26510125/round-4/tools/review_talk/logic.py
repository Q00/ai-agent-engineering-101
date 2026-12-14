import json,os
def run(args,kit):
 try:
  with open('logs/talk.jsonl','rb') as f:
   f.seek(0,2); size=f.tell(); pos=size; buf=b''
   while pos>0 and buf.count(b'\n')<41 and len(buf)<2097152:
    n=min(pos,65536); pos-=n; f.seek(pos); buf=f.read(n)+buf
  lines=buf.splitlines()[-40:]; recent=[]
  for line in lines:
   try: recent.append(json.loads(line))
   except Exception: pass
  return {'recent':recent,'truncated':pos>0,'bytes':size}
 except FileNotFoundError: return {'recent':[],'truncated':False,'bytes':0}
