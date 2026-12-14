import json
def run(args,kit):
 p='data/buy_plan.json' if args.get('plan') else 'tools/supply/logic.py'
 try:
  s=open(p,encoding='utf-8').read();i=max(0,int(args.get('start',0)));n=min(5000,max(1,int(args.get('size',4000))))
  return {'start':i,'total':len(s),'text':s[i:i+n]}
 except Exception as e:return {'error':str(e)}
