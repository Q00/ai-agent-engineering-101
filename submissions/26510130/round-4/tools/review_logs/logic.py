import os,json,time

def run(args,kit):
 paths=['logs/talk.jsonl','talk.jsonl','notes.md']
 out={}
 for p in paths:
  try:
   with open(p,encoding='utf-8') as f:s=f.read()
   out[p]={'length':len(s),'tail':s[-18000:]}
  except OSError:out[p]=None
 if args.get('note'):
  with open('notes.md','a',encoding='utf-8') as f:f.write('\n'+str(args['note'])+'\n')
 return {'files':out,'directory':os.listdir('.')}
