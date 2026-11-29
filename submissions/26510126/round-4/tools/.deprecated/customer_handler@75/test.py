import json,os

def test(run,kit):
 lines=[]
 try:
  with open('logs/talk.jsonl') as f:
   for line in f:
    try:
     row=json.loads(line)
     if float(row.get('ts',0))>=1795867200: lines.append(row)
    except Exception: pass
 except FileNotFoundError: pass
 for row in lines+[{'text':'사과 구매'},{'text':'결제서 보내주세요'}]:
  result=run({'text':str(row.get('text',row.get('message','')))},kit)
  assert not result.get('data',{}).get('checkout_jwt')
