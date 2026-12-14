import json,os
def run(args,kit):
 try:
  with open('logs/talk.jsonl',encoding='utf8') as f: lines=f.readlines()
  return {'total':len(lines),'recent':[json.loads(x) for x in lines[-40:]]}
 except FileNotFoundError: return {'total':0,'recent':[]}
